{{/* The release's name for its objects; short enough for a suffix within 63 characters. */}}
{{- define "eyes.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 50 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 50 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "eyes.labels" -}}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" }}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name | quote }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: eyes
{{- end -}}

{{/* Labels that select a component's pods; they never change across upgrades. Takes (dict "root" $ "component" …). */}}
{{- define "eyes.selector" -}}
app.kubernetes.io/name: {{ .root.Chart.Name }}
app.kubernetes.io/instance: {{ .root.Release.Name | quote }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{/* registry/repository@digest: a tag can be moved, a digest cannot. Takes (dict "root" $ "image" …). */}}
{{- define "eyes.image" -}}
{{- $registry := .root.Values.image.registry | trimSuffix "/" -}}
{{- if $registry }}{{ $registry }}/{{ end }}{{ .image.repository }}@{{ .image.digest }}
{{- end -}}

{{/* An OIDC URL is a concrete java.net.URI server address, even with a wildcard Ingress. */}}
{{- define "eyes.validateOidcUrl" -}}
{{- $authority := first (splitList "/" (trimPrefix "https://" .url)) -}}
{{- $host := regexReplaceAll ":[0-9]+$" $authority "" -}}
{{- $port := trimPrefix (printf "%s:" $host) $authority -}}
{{- if and (ne $host $authority) (or (gt (len $port) 5) (lt (atoi $port) 1) (gt (atoi $port) 65535)) -}}
{{- fail (printf "auth.oidc.%s requires a port between 1 and 65535 written with at most five digits" .key) -}}
{{- end -}}
{{- $octet := "(25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])" -}}
{{- $ipv4 := printf "(%s\\.){3}%s" $octet $octet -}}
{{- $valid := false -}}
{{- if and (hasPrefix "[" $host) (hasSuffix "]" $host) -}}
{{- /* Count a trailing IPv4 literal as two groups. A single :: replaces one or more groups. */ -}}
{{- $ip := regexReplaceAll (printf ":%s$" $ipv4) (trimSuffix "]" (trimPrefix "[" $host)) ":0:0" -}}
{{- $groups := len (regexFindAll "[a-fA-F0-9]+" $ip -1) -}}
{{- $gaps := len (regexFindAll "::" $ip -1) -}}
{{- $invalid := regexMatch "[^:a-fA-F0-9]|[a-fA-F0-9]{5}|:::|^:[^:]|[^:]:$" $ip -}}
{{- $valid = and (not $invalid) (or (and (eq $gaps 0) (eq $groups 8)) (and (eq $gaps 1) (lt $groups 8))) -}}
{{- else -}}
{{- $name := trimSuffix "." $host -}}
{{- $dns := regexMatch "^[a-zA-Z0-9]([-a-zA-Z0-9]{0,61}[a-zA-Z0-9])?(\\.[a-zA-Z0-9]([-a-zA-Z0-9]{0,61}[a-zA-Z0-9])?)*$" $name -}}
{{- $tld := or (not (contains "." $name)) (regexMatch "\\.[a-zA-Z][^.]*$" $name) -}}
{{- $valid = or (and (le (len $name) 253) $dns $tld) (regexMatch (printf "^%s$" $ipv4) $host) -}}
{{- end -}}
{{- if not $valid -}}{{- fail (printf "auth.oidc.%s requires a concrete DNS name or IP address" .key) -}}{{- end -}}
{{- $unescaped := regexReplaceAll "%[a-fA-F0-9]{2}" (trimPrefix $authority (trimPrefix "https://" .url)) "" -}}
{{- if regexMatch "[%\\p{Cc}\\p{Z}\\x{FEFF}<>\"{}|^`\\[\\]\\\\]" $unescaped -}}
{{- fail (printf "auth.oidc.%s requires a valid URI path" .key) -}}
{{- end -}}
{{- end -}}

{{/* "key=value" pairs of a map, joined with commas, keys in order. */}}
{{- define "eyes.pairs" -}}
{{- $pairs := list -}}
{{- range $key, $value := . -}}
{{- $pairs = append $pairs (printf "%s=%s" $key (toString $value)) -}}
{{- end -}}
{{- join "," $pairs -}}
{{- end -}}

{{/* The namespaces the platform reads, each once and in order, as a JSON list. */}}
{{- define "eyes.readNamespaces" -}}
{{- $namespaces := list -}}
{{- range $stand, $list := .Values.kubernetes.stands -}}
{{- $namespaces = concat $namespaces $list -}}
{{- end -}}
{{- $namespaces = concat $namespaces .Values.kubernetes.extraNamespaces -}}
{{- $namespaces | uniq | sortAlpha | toJson -}}
{{- end -}}

{{/* Whether the platform is given root certificates of the organisation. */}}
{{- define "eyes.trust" -}}
{{- if or .Values.trust.certificates .Values.trust.configMap }}true{{ end -}}
{{- end -}}

{{/* A pod's security context: never root, the runtime's seccomp profile. Takes the component's values. */}}
{{- define "eyes.podSecurityContext" -}}
runAsNonRoot: true
runAsUser: {{ .runAsUser }}
runAsGroup: {{ .runAsGroup }}
fsGroup: {{ .runAsGroup }}
seccompProfile:
  type: RuntimeDefault
{{- end -}}

{{/* Every container's security context: no root, no capabilities, nothing written outside its volumes. */}}
{{- define "eyes.containerSecurityContext" -}}
runAsNonRoot: true
runAsUser: {{ .runAsUser }}
runAsGroup: {{ .runAsGroup }}
allowPrivilegeEscalation: false
privileged: false
readOnlyRootFilesystem: true
capabilities:
  drop:
    - ALL
seccompProfile:
  type: RuntimeDefault
{{- end -}}

{{/* Replicas spread over nodes: one node going down takes one replica. Takes (dict "root" $ "component" … "when" …). */}}
{{- define "eyes.spread" -}}
- maxSkew: 1
  topologyKey: kubernetes.io/hostname
  whenUnsatisfiable: {{ .when }}
  labelSelector:
    matchLabels:
      {{- include "eyes.selector" (dict "root" .root "component" .component) | nindent 6 }}
{{- end -}}
