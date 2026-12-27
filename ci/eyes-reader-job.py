#!/usr/bin/env python3
"""Universal CI/CD helper for Eyes CLI readers: scan build artifacts and publish manifests on deploy (Jenkins, Ansible, GitLab, TeamCity, GitHub)."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit


ARTIFACTS = Path(".eyes-reader")
MANIFEST = "manifest.json"
SCAN_RECEIPT = "scanned.json"
CHECK_RECEIPT = "checked.json"
MAX_MANIFEST = 4 * 1024 * 1024
RESERVED_SCAN_OPTIONS = {
    "--out", "--manifest", "--platform", "--environment", "--image", "--settings-label",
    "--build-jdk", "--fail-on-breaking", "--allow-http",
}
COMMIT_VARS = ("EYES_COMMIT", "GIT_COMMIT", "CI_COMMIT_SHA", "GITHUB_SHA", "BUILD_VCS_NUMBER")
RUN_VARS = ("EYES_RUN_ID", "CI_PIPELINE_ID", "BUILD_ID", "GITHUB_RUN_ID", "BUILD_NUMBER")
HOST_RE = re.compile(r"^(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")
SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
SCP_REMOTE_RE = re.compile(r"^(?:([^@:/\\\s]+)@)?([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*):([A-Za-z0-9._/-]+)$")
ORIGIN_SECTION_RE = re.compile(r'^\[\s*remote\s+"origin"\s*]$', re.IGNORECASE)
ANY_SECTION_RE = re.compile(r"^\[.*]$")
URL_KEY_RE = re.compile(r"^url\s*=\s*(.+)$", re.IGNORECASE)


class Failed(Exception):
    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


def argv(environment, variable, required=False):
    try:
        values = json.loads(environment.get(variable, "[]"))
    except ValueError:
        raise Failed("%s must be a JSON array of strings." % variable) from None
    if (not isinstance(values, list) or len(values) > 512 or (required and not values)
            or any(not isinstance(value, str) or "\0" in value for value in values)):
        raise Failed("%s must be a JSON array of strings." % variable)
    return values


def need(environment, variable):
    value = environment.get(variable, "")
    if not value.strip():
        raise Failed("Set %s." % variable)
    return value


def first_set(environment, names):
    for name in names:
        value = environment.get(name, "").strip()
        if value:
            return value
    return ""


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def commit_of(environment):
    commit = first_set(environment, COMMIT_VARS).lower()
    if commit and re.fullmatch(r"[0-9a-f]{7,64}", commit) is None:
        raise Failed("Invalid commit SHA in environment.")
    return commit


def normalize_repository(raw):
    if not raw or len(raw) > 2000:
        return ""
    text = raw.strip()
    if not text or any(ord(ch) <= 32 or ord(ch) == 127 or ch == "\\" for ch in text):
        return ""
    if "://" in text:
        scheme, rest = text.split("://", 1)
        scheme = scheme.lower()
        rest = rest.split("?", 1)[0].split("#", 1)[0]
        if scheme not in ("https", "http", "ssh", "git+ssh", "git") or "/" not in rest:
            return ""
        keep_port = scheme in ("https", "http")
        out_scheme = scheme if keep_port else "https"
        authority, path = rest.split("/", 1)
        if "@" in authority:
            authority = authority.rsplit("@", 1)[1]
        elif "@" in path and ":" in authority:
            user_candidate = authority.split(":", 1)[0]
            if "." not in user_candidate and user_candidate.lower() != "localhost":
                after_at = path.split("@", 1)[1]
                if "/" not in after_at:
                    return ""
                authority, path = after_at.split("/", 1)
        host, port = authority, ""
        if ":" in authority:
            host_part, port_part = authority.rsplit(":", 1)
            if not port_part.isdigit() or not (1 <= int(port_part) <= 65535):
                return ""
            host = host_part
            port_num = int(port_part)
            default_port = (out_scheme == "https" and port_num == 443) or (out_scheme == "http" and port_num == 80)
            if keep_port and not default_port:
                port = f":{port_num}"
        return _build_repo_url(out_scheme, host, port, path)
    scp = SCP_REMOTE_RE.match(text.split("?", 1)[0].split("#", 1)[0])
    if scp:
        user, host, path = scp.groups()
        if user is None and "." not in host:
            return ""
        return _build_repo_url("https", host, "", path)
    return ""


def _build_repo_url(scheme, host, port, raw_path):
    lower_host = host.lower()
    if not HOST_RE.match(lower_host):
        return ""
    trimmed = raw_path.strip("/")
    if trimmed.lower().endswith(".git"):
        trimmed = trimmed[:-4].rstrip("/")
    if not trimmed or "//" in trimmed:
        return ""
    parts = trimmed.split("/")
    if len(parts) < 2 or any(not part or part in (".", "..") or not SEGMENT_RE.match(part) for part in parts):
        return ""
    return f"{scheme}://{lower_host}{port}/{'/'.join(parts)}"


def _git_directories(start):
    current = Path(start).resolve()
    while True:
        git = current / ".git"
        try:
            if git.is_dir():
                return _with_commondir(git)
            if git.is_file():
                body = git.read_text(encoding="utf-8", errors="replace").strip()
                if not body.startswith("gitdir:"):
                    return ()
                pointed = (current / body[len("gitdir:"):].strip()).resolve()
                return _with_commondir(pointed) if pointed.is_dir() else ()
            if git.exists():
                return ()
        except OSError:
            return ()
        if current.parent == current:
            return ()
        current = current.parent


def _with_commondir(git_dir):
    common = git_dir
    common_file = git_dir / "commondir"
    if common_file.is_file():
        resolved = (git_dir / common_file.read_text(encoding="utf-8", errors="replace").strip()).resolve()
        if resolved.is_dir():
            common = resolved
    return (git_dir,) if common == git_dir else (git_dir, common)


def _origin_from_config(config_file):
    if not config_file.is_file():
        return ""
    try:
        in_origin = False
        for raw_line in config_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("#", ";")):
                continue
            if ANY_SECTION_RE.match(line):
                in_origin = bool(ORIGIN_SECTION_RE.match(line))
                continue
            if not in_origin:
                continue
            matched = URL_KEY_RE.match(line)
            if matched:
                val = matched.group(1).strip()
                if len(val) >= 2 and val.startswith('"') and val.endswith('"'):
                    return val[1:-1].replace('\\"', '"').replace("\\\\", "\\")
                for idx, ch in enumerate(val):
                    if ch in ("#", ";") and idx > 0 and val[idx - 1].isspace():
                        val = val[:idx]
                        break
                return val.strip()
    except OSError:
        return ""
    return ""


def repository_of(environment, start=None):
    candidates = []
    for key in ("EYES_REPOSITORY", "CI_PROJECT_URL"):
        if environment.get(key, "").strip():
            candidates.append(environment[key].strip())
    gh_server = environment.get("GITHUB_SERVER_URL", "").strip().rstrip("/")
    gh_repo = environment.get("GITHUB_REPOSITORY", "").strip().lstrip("/")
    if gh_server and gh_repo:
        candidates.append(f"{gh_server}/{gh_repo}")
    if environment.get("GIT_URL", "").strip():
        candidates.append(environment["GIT_URL"].strip())
    for candidate in candidates:
        normalized = normalize_repository(candidate)
        if normalized:
            return normalized
    for git_dir in _git_directories(start or Path.cwd()):
        origin = _origin_from_config(git_dir / "config")
        normalized = normalize_repository(origin)
        if normalized:
            return normalized
    return ""


def run_id_of(environment):
    run_id = first_set(environment, RUN_VARS)
    if run_id and re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", run_id) is None:
        raise Failed("Invalid pipeline/build run identifier.")
    return run_id


def destination_of(environment):
    platform = need(environment, "EYES_PLATFORM_URL").strip().rstrip("/")
    stand = need(environment, "EYES_ENVIRONMENT").strip()
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", stand) is None:
        raise Failed("Set EYES_ENVIRONMENT to a valid Eyes stand ID.")
    return ["--platform", platform, "--environment", stand]


def receipt_scope(environment, checked):
    if checked:
        # Keep existing GitLab check artifacts bound to their comparison target.
        pipeline = need(environment, "CI_PIPELINE_ID")
        commit = need(environment, "CI_COMMIT_SHA")
        if not re.fullmatch(r"[0-9]+", pipeline) or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit):
            raise Failed("Use the pipeline ID and commit SHA supplied by GitLab.")
        _, platform, _, stand = destination_of(environment)
        target = [platform, stand]
        if "EYES_SETTINGS_LABEL" in environment:
            target.append(environment["EYES_SETTINGS_LABEL"])
        comparison = json.dumps(target, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return {"pipeline": pipeline, "commit": commit, "comparison": fingerprint(comparison)}
    run = run_id_of(environment)
    commit = commit_of(environment)
    if not run and not commit:
        raise Failed("Set EYES_RUN_ID or EYES_COMMIT to identify the staged build.")
    return {"run": run, "commit": commit}


def settings_label_args(environment):
    return ["--settings-label", environment["EYES_SETTINGS_LABEL"]] if "EYES_SETTINGS_LABEL" in environment else []


def trusted_branch(environment, *, require_gitlab=False):
    if (environment.get("CI_PIPELINE_SOURCE") in ("merge_request_event", "external_pull_request_event")
            or environment.get("GITHUB_EVENT_NAME", "").startswith("pull_request")
            or environment.get("CHANGE_ID")):
        return False
    if (require_gitlab or environment.get("GITLAB_CI") == "true" or "CI_PIPELINE_SOURCE" in environment
            or "CI_COMMIT_REF_PROTECTED" in environment):
        return (environment.get("CI_COMMIT_REF_PROTECTED") == "true"
                and bool(environment.get("CI_COMMIT_BRANCH"))
                and not environment.get("CI_COMMIT_TAG"))
    return True


def validate_check(reader, environment):
    token = environment.get("EYES_CHECK_TOKEN")
    if not token:
        return
    if not trusted_branch(environment, require_gitlab=True):
        raise Failed("Authenticated Eyes checks require a protected GitLab branch outside merge requests.")
    if (not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", token) or token.startswith(("eyes_scan_", "eyes_pub_"))
            or any(token == environment.get(key, "").strip() for key in ("EYES_RUNNER_TOKEN", "EYES_SCAN_RUNNER_TOKEN",
                                                                        "EYES_SCAN_EVENT_TOKEN"))):
        raise Failed("Set a valid dedicated EYES_CHECK_TOKEN.")
    if any(arg.split("=", 1)[0] == "--platform" for arg in reader):
        raise Failed("Configure the check destination only via EYES_PLATFORM_URL.")
    url = need(environment, "EYES_PLATFORM_URL")
    try:
        base = urlsplit(url)
        if (not base.hostname or base.port == 0 or base.username is not None
                or re.search(r"[\s\\?#\x00-\x1f\x7f]", url)
                or not (base.scheme == "https" or base.scheme == "http" and base.hostname in ("127.0.0.1", "localhost", "::1"))):
            raise ValueError
    except ValueError:
        raise Failed("Authenticated checks require a trusted HTTPS EYES_PLATFORM_URL (HTTP only on loopback).") from None


def invoke(reader, action, arguments, environment):
    child = environment.copy()
    for name in ("REGISTRY_CHECK_TOKEN", "REGISTRY_PUBLISH_TOKEN", "PLATFORM_REGISTRY_CHECK_TOKEN",
                 "PLATFORM_REGISTRY_PUBLISH_TOKEN", "PLATFORM_REGISTRY_CHECKTOKEN", "PLATFORM_REGISTRY_PUBLISHTOKEN",
                 "EYES_SCAN_RUNNER_TOKEN", "EYES_SCAN_EVENT_TOKEN", "MCP_TOKENS",
                 "ARTIFACTORY_TOKEN", "ARTIFACTORY_API_KEY"):
        child.pop(name, None)
    for name in ("EYES_RUNNER_TOKEN", "EYES_TOKEN", "EYES_CHECK_TOKEN"):
        value = child.pop(name, "")
        if value and any(arg == value or arg.endswith("=" + value) or (len(value) >= 32 and value in arg)
                         for arg in [*reader, *arguments]):
            raise Failed("Do not pass Eyes credentials in arguments.")
    credential = {"check": "EYES_CHECK_TOKEN", "publish": "EYES_TOKEN"}.get(action)
    secret = environment.get(credential)
    if secret:
        child[credential] = secret
    try:
        result = subprocess.run([*reader, action, *arguments], env=child, check=False, shell=False,
                                capture_output=bool(secret))
    except OSError:
        raise Failed("Could not start the Eyes reader for %s." % action) from None
    if secret:
        for stream, output in ((sys.stdout, result.stdout), (sys.stderr, result.stderr)):
            stream.buffer.write(output.replace(os.fsencode(secret), b"[REDACTED]"))
    if result.returncode:
        if action == "check" and result.returncode == 1:
            raise Failed("Eyes detected a breaking change. The manifest did not pass the check.", 1)
        raise Failed("Eyes reader %s exited with status %d." % (action, result.returncode))


def read_file(path, maximum):
    if path.is_symlink() or not path.is_file():
        raise Failed("Missing Eyes artifact %s." % path.name)
    with path.open("rb") as stream:
        body = stream.read(maximum + 1)
    if not body or len(body) > maximum:
        raise Failed("Invalid size for Eyes artifact %s." % path.name)
    return body


def scan_into(reader, manifest, environment):
    arguments = argv(environment, "EYES_SCAN_ARGS_JSON", required=True)
    if any(value.split("=", 1)[0] in RESERVED_SCAN_OPTIONS for value in arguments):
        raise Failed("EYES_SCAN_ARGS_JSON may only configure the scan input.")
    commit = commit_of(environment)
    repository = repository_of(environment)
    scan_args = list(arguments)
    options = {arg.split("=", 1)[0] for arg in arguments}
    if commit and options.isdisjoint({"--commit", "--declared"}):
        scan_args.extend(("--commit", commit))
    if repository and options.isdisjoint({"--repository", "--declared"}):
        scan_args.extend(("--repository", repository))
    invoke(reader, "scan", [*scan_args, "--out", str(manifest)], environment)
    return read_file(manifest, MAX_MANIFEST)


def stage(reader, directory, environment, checked):
    scope = receipt_scope(environment, checked)
    if checked:
        validate_check(reader, environment)
    with tempfile.TemporaryDirectory(prefix="working-", dir=directory) as temporary:
        manifest = Path(temporary) / MANIFEST
        scanned = scan_into(reader, manifest, environment)
        manifest.chmod(0o400)
        if checked:
            invoke(reader, "check", ["--manifest", str(manifest), *destination_of(environment),
                                     *settings_label_args(environment), "--fail-on-breaking", "true"], environment)
            if read_file(manifest, MAX_MANIFEST) != scanned:
                raise Failed("Manifest changed during the check.")
        receipt = Path(temporary) / (CHECK_RECEIPT if checked else SCAN_RECEIPT)
        receipt.write_text(json.dumps({**scope, "sha256": fingerprint(scanned)}, sort_keys=True) + "\n", encoding="utf-8")
        manifest.replace(directory / MANIFEST)
        receipt.replace(directory / receipt.name)


def publish(reader, directory, environment):
    need(environment, "EYES_TOKEN")
    destination = destination_of(environment)
    with tempfile.TemporaryDirectory(prefix="eyes-publish-") as temporary:
        exact = Path(temporary) / MANIFEST
        if directory.exists():
            manifest = read_file(directory / MANIFEST, MAX_MANIFEST)
            receipts = [name for name in (CHECK_RECEIPT, SCAN_RECEIPT) if (directory / name).is_file()]
            if len(receipts) != 1:
                raise Failed("Expected one receipt for the staged Eyes manifest.")
            try:
                receipt = json.loads(read_file(directory / receipts[0], 2048))
            except (ValueError, UnicodeError):
                raise Failed("Invalid Eyes artifact receipt.") from None
            scope = receipt_scope(environment, receipts[0] == CHECK_RECEIPT)
            if receipt != {**scope, "sha256": fingerprint(manifest)}:
                raise Failed("Eyes artifacts differ from the current build or checked destination.")
            exact.write_bytes(manifest)
        else:
            manifest = scan_into(reader, exact, environment)
        if environment.get("EYES_BUILD_JDK"):
            # Use the reader that produced the artifact, including scans run via eyes-scanner.
            try:
                producer = json.loads(manifest).get("reader", {}).get("name")
            except (ValueError, AttributeError, RecursionError):
                raise Failed("Invalid Eyes manifest.") from None
            if producer == "eyes-reader-python":
                raise Failed("The Python reader does not support --build-jdk. Unset EYES_BUILD_JDK.")
        exact.chmod(0o400)
        metadata = settings_label_args(environment)
        for option, variable in (("--image", "EYES_IMAGE"), ("--build-jdk", "EYES_BUILD_JDK"), ("--allow-http", "EYES_ALLOW_HTTP")):
            if environment.get(variable):
                metadata.extend((option, environment[variable]))
        invoke(reader, "publish", ["--manifest", str(exact), *destination, *metadata], environment)


def main(arguments=None, environment=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    environment = dict(os.environ if environment is None else environment)
    try:
        if arguments not in (["scan"], ["check"], ["publish"]):
            raise Failed("Run eyes-reader-job.py scan, check or publish.")
        action = arguments[0]
        check_token = environment.get("EYES_CHECK_TOKEN", "").strip()
        if action != "scan" and check_token and check_token == environment.get("EYES_TOKEN", "").strip():
            raise Failed("Use distinct EYES_CHECK_TOKEN and EYES_TOKEN.")
        if action == "publish" and (environment.get("EYES_PUBLISH") != "true" or not trusted_branch(environment)):
            raise Failed("Eyes publication requires EYES_PUBLISH=true on a deployment branch (a protected branch in GitLab).")
        directory = ARTIFACTS
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise Failed("Eyes artifacts must be in a local .eyes-reader directory.")
        if action != "publish":
            directory.mkdir(mode=0o700, exist_ok=True)
            for name in (SCAN_RECEIPT, CHECK_RECEIPT, MANIFEST):
                (directory / name).unlink(missing_ok=True)
        reader = argv(environment, "EYES_READER_ARGV_JSON", required=True)
        if not reader[0]:
            raise Failed("Set the executable in EYES_READER_ARGV_JSON.")
        if action == "publish":
            publish(reader, directory, environment)
        else:
            stage(reader, directory, environment, checked=action == "check")
        return 0
    except Failed as failed:
        print("eyes: " + str(failed), file=sys.stderr)
        return failed.code
    except OSError:
        print("eyes: could not access the local manifest artifacts.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
