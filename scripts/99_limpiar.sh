#!/usr/bin/env bash
# =============================================================================
# 99_limpiar.sh - Elimina los recursos de CloudWatch y SNS creados por el EFT
# Se usa al terminar la grabación de evidencias para no seguir pagando.
# NO borra la EC2 (se detiene o termina desde la consola del Learner Lab).
# Uso: CONFIRMAR=si bash scripts/99_limpiar.sh
# =============================================================================

# Aborta ante errores, variables no definidas o fallos en un pipe.
set -euo pipefail

# Región del laboratorio.
export AWS_REGION="${AWS_REGION:-us-east-1}"
# Protección: exige confirmación explícita porque la acción es irreversible.
[ "${CONFIRMAR:-no}" = "si" ] || { echo "Acción destructiva. Ejecutar con CONFIRMAR=si" >&2; exit 1; }
# ID de la cuenta, para armar el ARN del tópico.
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"

# Borra las alarmas cuyo nombre empieza con AndysMotors-.
aws cloudwatch delete-alarms --alarm-names $(aws cloudwatch describe-alarms --alarm-name-prefix AndysMotors- --query 'MetricAlarms[].AlarmName' --output text) || true
# Borra el dashboard unificado.
aws cloudwatch delete-dashboards --dashboard-names AndysMotors-EFT-Unificado || true
# Borra cada filtro métrico del log group.
for f in $(aws logs describe-metric-filters --log-group-name /andysmotors/plataformas --query 'metricFilters[].filterName' --output text); do
  # Elimina el filtro.
  aws logs delete-metric-filter --log-group-name /andysmotors/plataformas --filter-name "$f"
done
# Borra el log group (y con él todos los logs ingeridos).
aws logs delete-log-group --log-group-name /andysmotors/plataformas || true
# Borra el tópico SNS (y sus suscripciones).
aws sns delete-topic --topic-arn "arn:aws:sns:${AWS_REGION}:${ACCOUNT_ID}:andysmotors-alertas" || true
# Detiene el agente de CloudWatch en la instancia.
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a stop || true
# Mensaje final.
echo "Recursos de CloudWatch y SNS eliminados. Las métricas personalizadas expiran solas (15 meses)."
