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
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: eyes
{{- end -}}

{{/* Labels that select a component's pods; they never change across upgrades. Takes (dict "root" $ "component" …). */}}
{{- define "eyes.selector" -}}
app.kubernetes.io/name: {{ .root.Chart.Name }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{/* registry/repository@digest: a tag can be moved, a digest cannot. Takes (dict "root" $ "image" …). */}}
{{- define "eyes.image" -}}
{{- $registry := .root.Values.image.registry | trimSuffix "/" -}}
{{- if $registry }}{{ $registry }}/{{ end }}{{ .image.repository }}@{{ .image.digest }}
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
