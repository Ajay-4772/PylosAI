{{- define "pylosai.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "pylosai.fullname" -}}
{{- printf "%s-%s" .Release.Name (include "pylosai.name" .) | trunc 63 | trimSuffix "-" -}}
{{- end -}}
