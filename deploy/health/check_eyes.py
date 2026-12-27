"""Independent, read-only Eyes availability check for an external scheduler."""

import argparse
import http.client
import json
import math
import re
import sys
import time
from urllib.parse import urlsplit

WATCH = re.compile(r"^eyes_platform_watch_success_timestamp_seconds(?:\{.*\})?\s+(\S+)", re.MULTILINE)
MAX_BYTES = 8 * 1024 * 1024


class ProbeResponse(http.client.HTTPResponse):
    # CPython otherwise treats EOF in trailers as a complete chunked response.
    # Keep its chunk parser, but require the terminating empty line and cap the trailer section.
    def _read_and_discard_trailer(self):
        remaining = 64 * 1024
        while remaining:
            line = self.fp.readline(remaining + 1)
            if len(line) > remaining or not line.endswith(b"\r\n"):
                raise ValueError("invalid or incomplete HTTP trailers")
            if line == b"\r\n":
                return
            remaining -= len(line)
        raise ValueError("response trailers too large")


def read(base, path, timeout):
    target = urlsplit(base)
    if (target.scheme not in ("http", "https") or not target.hostname or
            target.username is not None or target.query or target.fragment):
        raise ValueError("invalid service address")
    client = http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
    conn = client(target.hostname, target.port, timeout=timeout)
    conn.response_class = ProbeResponse
    try:
        conn.request("GET", target.path.rstrip("/") + path)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("unexpected HTTP status")
        # A bounded read can return a short prefix on EOF without raising IncompleteRead.
        # HTTPResponse validates chunk framing itself and updates length as it reads.
        expected = response.length
        if expected is not None and expected > MAX_BYTES:
            raise ValueError("response too large")
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError("response too large")
        if expected is not None and len(body) != expected:
            raise ValueError("incomplete response")
        return body.decode("utf-8")
    finally:
        conn.close()


def recent(metrics, now, max_age):
    samples = WATCH.findall(metrics)
    if not samples:
        return False
    for sample in samples:
        stamp = float(sample)
        if not math.isfinite(stamp) or stamp <= 0 or not -5 <= now - stamp <= max_age:
            return False
    return True


def check(platform, console, max_age, timeout):
    probes = {
        "database-readiness": lambda: json.loads(read(platform, "/actuator/health/readiness", timeout)).get("status") == "UP",
        "map-watch": lambda: recent(read(platform, "/actuator/prometheus", timeout), time.time(), max_age),
    }
    if console:
        probes["console-server"] = lambda: read(console, "/health", timeout).strip() == "ready"
        probes["console-entry"] = lambda: 'id="root"' in read(console, "/platform-health", timeout)
    failed = []
    for name, probe in probes.items():
        try:
            if probe():
                continue
        except (AttributeError, ValueError, OSError, http.client.HTTPException):
            # Avoid sending URLs, response bodies or credentials to monitoring logs.
            pass
        failed.append(name)
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", required=True, help="internal platform Service URL, without /actuator")
    parser.add_argument("--console", help="console URL served by Eyes nginx")
    parser.add_argument("--max-age", type=int, default=120, help="maximum age of the watch cycle in seconds")
    parser.add_argument("--timeout", type=int, default=5, help="socket timeout in seconds per request")
    args = parser.parse_args()
    if min(args.max_age, args.timeout) <= 0:
        parser.error("--timeout and --max-age must be positive")
    failed = check(args.platform, args.console, args.max_age, args.timeout)
    print("Eyes CRITICAL " + ", ".join(failed) if failed else "Eyes OK")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
