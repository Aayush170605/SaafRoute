{{/* Pieces that every service uses, written once. */}}

{{/* Our programs don't need to be root, write to their own disk, or talk to Kubernetes. So they can't. */}}
{{- define "saafroute.pod" -}}
automountServiceAccountToken: false
enableServiceLinks: false
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  seccompProfile: { type: RuntimeDefault }
{{- end }}

{{- define "saafroute.container" -}}
imagePullPolicy: IfNotPresent
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: { drop: [ALL] }
{{- end }}

{{/* Where traces and numbers go (CP-20). */}}
{{- define "saafroute.watching" -}}
- { name: OTEL_EXPORTER_OTLP_TRACES_ENDPOINT, value: "http://jaeger:4318/v1/traces" }
- { name: OTEL_EXPORTER_OTLP_METRICS_ENDPOINT, value: "http://prometheus:9090/api/v1/otlp/v1/metrics" }
{{- end }}

{{/* Put the copies on different nodes if possible, so losing one node doesn't stop all of them. */}}
{{- define "saafroute.spread" -}}
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: kubernetes.io/hostname
    whenUnsatisfiable: ScheduleAnyway
    labelSelector: { matchLabels: { app: {{ . }} } }
{{- end }}

{{/* A stopped copy keeps answering for 5 more seconds. In that time everybody hears that it is going away. Without this,
     a few requests still arrive at a copy that is already gone. */}}
{{- define "saafroute.goodbye" -}}
lifecycle: { preStop: { sleep: { seconds: 5 } } }
{{- end }}
