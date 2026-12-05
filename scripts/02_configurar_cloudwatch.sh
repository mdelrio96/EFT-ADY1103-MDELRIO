#!/usr/bin/env bash
# =============================================================================
# 02_configurar_cloudwatch.sh - Pipeline CloudWatch de Andys Motors (AC-4, AC-5, AC-7)
#   log group -> agente -> filtros métricos (namespace AndysMotors) -> SNS
#   -> alarmas -> dashboard unificado.
# Se ejecuta EN LA EC2 (rol LabInstanceProfile). No contiene credenciales:
# la CLI toma las credenciales temporales del rol de la instancia.
# Uso: CORREO_ALERTAS=soporte@ejemplo.cl RESPONSABLE=nombre.apellido \
#      bash scripts/02_configurar_cloudwatch.sh
# IMPORTANTE: ejecutar ANTES de la simulación. Los filtros métricos solo
# cuentan eventos posteriores a su creación.
# =============================================================================

# -e: aborta ante el primer error; -u: error si se usa una variable no definida; pipefail: falla si falla un comando del pipe.
set -euo pipefail

# --- Variables de entrada -----------------------------------------------------
# Región del Learner Lab (se puede sobrescribir exportando AWS_REGION).
export AWS_REGION="${AWS_REGION:-us-east-1}"
# Correo que recibirá las alertas; obligatorio, sin valor por defecto.
CORREO_ALERTAS="${CORREO_ALERTAS:?Definir CORREO_ALERTAS con el correo de soporte}"
# Valor del tag Responsable (formato nombre.apellido); obligatorio.
RESPONSABLE="${RESPONSABLE:?Definir RESPONSABLE en formato nombre.apellido}"
# Carpeta raíz del repositorio (este script vive en <raiz>/scripts/).
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
# Log group centralizado de las 6 plataformas.
LG="/andysmotors/plataformas"
# Namespace de las métricas de negocio.
NS="AndysMotors"
# Nombre del tópico SNS (el mismo de la EP4).
TOPICO="andysmotors-alertas"
# Nombre del dashboard unificado.
DASH="AndysMotors-EFT-Unificado"

# --- Datos de la cuenta y de la instancia (se obtienen en tiempo de ejecución) --
# ID de la cuenta AWS del laboratorio, para armar ARN.
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
# Token IMDSv2 de 5 minutos para consultar los metadatos de la instancia.
TOKEN="$(curl -sX PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')"
# ID de la instancia EC2 donde corre el script.
INSTANCE_ID="$(curl -s -H "X-aws-ec2-metadata-token: ${TOKEN}" http://169.254.169.254/latest/meta-data/instance-id)"
# Se exportan para el reemplazo de variables en la plantilla del dashboard.
export ACCOUNT_ID INSTANCE_ID

# --- Tags FinOps comunes (taxonomía de finops/taxonomia-tags.md) ---------------
# Formato clave=valor separado por comas (lo usa "logs create-log-group").
TAGS_LOGS="Proyecto=AndysMotors-Observabilidad,Entorno=Laboratorio,Responsable=${RESPONSABLE},CentroDeCostos=CC-TI-100,Plataforma=observabilidad,AccionCorrectiva=AC-4"
# Función que arma el formato Key=..,Value=.. (lo usan SNS y CloudWatch) para una plataforma y una AC.
tags_kv() {
  # $1 = plataforma, $2 = acción correctiva.
  echo "Key=Proyecto,Value=AndysMotors-Observabilidad Key=Entorno,Value=Laboratorio Key=Responsable,Value=${RESPONSABLE} Key=CentroDeCostos,Value=CC-TI-100 Key=Plataforma,Value=$1 Key=AccionCorrectiva,Value=$2"
}

# =============================================================================
# 1. Log group con tags y retención (antes de iniciar el agente)
# =============================================================================
# Mensaje de avance.
echo "[1/6] Log group ${LG}"
# Consulta si el log group ya existe (coincidencia exacta del nombre); así un error real (permisos, tags inválidos) no se confunde con "ya existía".
if [ "$(aws logs describe-log-groups --log-group-name-prefix "${LG}" --query "length(logGroups[?logGroupName=='${LG}'])" --output text)" = "0" ]; then
  # No existe: lo crea con los tags; cualquier fallo aborta el script y queda visible.
  aws logs create-log-group --log-group-name "${LG}" --tags "${TAGS_LOGS}"
else
  # Ya existía: se conserva; 03_etiquetar.sh vuelve a aplicar los tags de la taxonomía.
  echo "  (ya existía)"
fi
# Fija la retención en 30 días (rotación de logs, control de costo).
aws logs put-retention-policy --log-group-name "${LG}" --retention-in-days 30

# =============================================================================
# 2. CloudWatch Agent: instalación y carga de la configuración del repositorio
# =============================================================================
# Mensaje de avance.
echo "[2/6] CloudWatch Agent"
# Instala el agente desde los repositorios de Amazon Linux 2023 (idempotente).
sudo dnf install -y amazon-cloudwatch-agent >/dev/null
# Carga la configuración (-a fetch-config), en modo EC2 (-m ec2), desde el archivo del repo, y arranca (-s).
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl \
  -a fetch-config -m ec2 -c "file:${RAIZ}/cloudwatch/amazon-cloudwatch-agent.json" -s
# Muestra el estado del agente como evidencia (debe decir "running").
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a status

# =============================================================================
# 3. Filtros métricos (namespace AndysMotors). Ninguno usa "escenario de falla modificado".
# =============================================================================
# Mensaje de avance.
echo "[3/6] Filtros métricos"
# Función que crea un filtro: $1 nombre (= nombre de la métrica), $2 patrón, $3 valor, $4 unidad, $5 default ("" = sin default).
crear_filtro() {
  # Transformación base: métrica, namespace, valor y unidad.
  local transf="metricName=$1,metricNamespace=${NS},metricValue=$3,unit=$4"
  # Si se indicó default, se agrega (publica 0 cuando no hay eventos, para que la alarma vea datos).
  [ -n "$5" ] && transf="${transf},defaultValue=$5"
  # Crea o reemplaza el filtro métrico en el log group.
  aws logs put-metric-filter --log-group-name "${LG}" --filter-name "$1" \
    --filter-pattern "$2" --metric-transformations "${transf}"
  # Confirma en pantalla.
  echo "  filtro $1 OK"
}
# Alarma principal AC-5: el mensaje exacto que escribe agenda.js cuando descarta sin guardar.
crear_filtro AgendamientosDescartados '{ $.mensaje = "agendamiento descartado sin persistir" }' 1 Count 0
# CRM: oportunidades creadas sin cliente (escenario crm_huerfano).
crear_filtro OportunidadesSinCliente '{ $.mensaje = "oportunidad creada sin cliente asociado" }' 1 Count 0
# Denominador de la tasa de pagos fallidos: todo POST a /api/pagos atendido.
crear_filtro PagosTotales '{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" && $.metodo = "POST" }' 1 Count 0
# Numerador: pagos rechazados (402) o con error (5xx).
crear_filtro PagosFallidos '{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" && ($.status = 402 || $.status >= 500) }' 1 Count 0
# Pagos que superan el SLA de latencia de 3 s.
crear_filtro PagosLentos '{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" && $.duracion_ms > 3000 }' 1 Count 0
# Cualquier línea de nivel error (panel del dashboard, sin alarma).
crear_filtro ErroresAplicacion '{ $.nivel = "error" }' 1 Count 0
# Latencia de pagos en ms tomada del propio log (permite p95 en CloudWatch); sin default para no sesgar el percentil.
crear_filtro LatenciaPagosMs '{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" }' '$.duracion_ms' Milliseconds ""
# Heartbeat: HAProxy pide /health cada 5 s; si no llegan estas líneas, se cayó el agente o la instancia.
crear_filtro HeartbeatLogs '{ $.mensaje = "peticion atendida" && $.ruta = "/health" }' 1 Count ""
# Prueba el patrón principal con una línea de ejemplo (evidencia de trazabilidad, ind. 14).
aws logs test-metric-filter \
  --filter-pattern '{ $.mensaje = "agendamiento descartado sin persistir" }' \
  --log-event-messages '{"ts":"2026-11-14T13:12:00.000Z","nivel":"warn","servicio":"agenda","mensaje":"agendamiento descartado sin persistir","request_id":"ejemplo","sucursal":"Maipu"}'

# =============================================================================
# 4. SNS: tópico y suscripción de correo
# =============================================================================
# Mensaje de avance.
echo "[4/6] SNS"
# Crea el tópico sin tags (idempotente: si existe, devuelve el mismo ARN).
# Con --tags, AWS rechaza el create-topic si el tópico ya existe con otras etiquetas (caso de la EP4).
TOPIC_ARN="$(aws sns create-topic --name "${TOPICO}" --query TopicArn --output text)"
# Aplica las etiquetas FinOps aparte; si el rol no puede etiquetar, avisa y sigue (03_etiquetar.sh reintenta).
# shellcheck disable=SC2046  # se quiere la separación en palabras de tags_kv
aws sns tag-resource --resource-arn "${TOPIC_ARN}" --tags $(tags_kv observabilidad AC-5) \
  || echo "  AVISO: no se pudieron etiquetar el tópico SNS; se reintenta en 03_etiquetar.sh" >&2
# Suscribe el correo; AWS envía un mensaje de confirmación que hay que aceptar a mano.
aws sns subscribe --topic-arn "${TOPIC_ARN}" --protocol email --notification-endpoint "${CORREO_ALERTAS}" >/dev/null
# Recordatorio bloqueante: sin confirmar, la alarma no envía correo.
echo "  Revisar la bandeja de ${CORREO_ALERTAS} y CONFIRMAR la suscripción antes de simular."
# Lista las suscripciones: debe mostrar un ARN (confirmada) y no "PendingConfirmation".
aws sns list-subscriptions-by-topic --topic-arn "${TOPIC_ARN}" --query 'Subscriptions[].[Endpoint,SubscriptionArn]' --output table

# =============================================================================
# 5. Alarmas (todas con AlarmActions y OKActions al tópico SNS)
# =============================================================================
# Mensaje de avance.
echo "[5/6] Alarmas"
# Función para alarmas simples: $1 nombre, $2 métrica, $3 periodo, $4 evaluaciones, $5 umbral, $6 operador, $7 missing data, $8 plataforma, $9 AC, ${10} descripción.
crear_alarma() {
  # shellcheck disable=SC2046  # separación en palabras de tags_kv
  aws cloudwatch put-metric-alarm --alarm-name "$1" --alarm-description "${10}" \
    --namespace "${NS}" --metric-name "$2" --statistic Sum \
    --period "$3" --evaluation-periods "$4" --datapoints-to-alarm "$4" \
    --threshold "$5" --comparison-operator "$6" --treat-missing-data "$7" \
    --alarm-actions "${TOPIC_ARN}" --ok-actions "${TOPIC_ARN}" \
    --tags $(tags_kv "$8" "$9")
  # Confirma en pantalla.
  echo "  alarma $1 OK"
}
# AC-5 principal: 1 agendamiento descartado en 1 minuto ya es incidente (no ocurre en operación normal).
crear_alarma AndysMotors-Agenda-Silenciosa AgendamientosDescartados 60 1 1 GreaterThanOrEqualToThreshold notBreaching agenda AC-5 \
  "Agenda responde 201 sin guardar en BD. Cada evento ~CLP 279.720. Runbook: dashboard AndysMotors-EFT-Unificado."
# CRM: 1 oportunidad huérfana en 1 minuto.
crear_alarma AndysMotors-CRM-Oportunidades-Huerfanas OportunidadesSinCliente 60 1 1 GreaterThanOrEqualToThreshold notBreaching crm AC-5 \
  "Oportunidades sin cliente asociado. Cada una ~CLP 186.480. Revisar integración web -> CRM."
# Pagos lentos: 3 o más pagos sobre 3 s en cada uno de 2 minutos consecutivos (periodo 60 s, 2 de 2 evaluaciones).
crear_alarma AndysMotors-Pagos-Lentos PagosLentos 60 2 3 GreaterThanOrEqualToThreshold notBreaching pagos AC-5 \
  "Pagos sobre el SLA de 3 s. Revisar p95 de gateway-externo en Grafana (Infraestructura)."
# Pipeline: menos de 1 heartbeat en 5 minutos = agente o instancia caída; los datos faltantes cuentan como falla.
crear_alarma AndysMotors-Pipeline-Logs HeartbeatLogs 300 1 1 LessThanThreshold breaching observabilidad AC-4 \
  "No llegan logs de /health en 5 min: CloudWatch Agent o EC2 caídos (SPOF). Las demás alarmas quedan ciegas."

# Alarma con metric math: tasa de pagos fallidos > 10 % en 3 minutos seguidos.
# Las métricas se pasan como JSON en línea: m1 y m2 no se devuelven, solo e1 (la expresión).
# shellcheck disable=SC2046  # separación en palabras de tags_kv
aws cloudwatch put-metric-alarm --alarm-name AndysMotors-Pagos-Fallidos \
  --alarm-description "Pagos fallidos sobre 10 % (normal ~5 %). Exceso x 22 % abandono x CLP 1.132.200." \
  --evaluation-periods 3 --datapoints-to-alarm 3 --threshold 10 \
  --comparison-operator GreaterThanThreshold --treat-missing-data notBreaching \
  --alarm-actions "${TOPIC_ARN}" --ok-actions "${TOPIC_ARN}" \
  --tags $(tags_kv pagos AC-5) \
  --metrics '[
    {"Id":"m1","MetricStat":{"Metric":{"Namespace":"AndysMotors","MetricName":"PagosFallidos"},"Period":60,"Stat":"Sum"},"ReturnData":false},
    {"Id":"m2","MetricStat":{"Metric":{"Namespace":"AndysMotors","MetricName":"PagosTotales"},"Period":60,"Stat":"Sum"},"ReturnData":false},
    {"Id":"e1","Expression":"100 * m1 / m2","Label":"Pagos fallidos %","ReturnData":true}
  ]'
# Confirma en pantalla.
echo "  alarma AndysMotors-Pagos-Fallidos OK"

# FinOps (IL 4.3): ingesta de logs sobre ~26,6 MB/h (presupuesto 12,96 GB/mes x 1,5 de margen).
# shellcheck disable=SC2046  # separación en palabras de tags_kv
aws cloudwatch put-metric-alarm --alarm-name AndysMotors-FinOps-Ingesta-Logs \
  --alarm-description "Ingesta de logs sobre el presupuesto horario. Revisar filtros exclude del agente." \
  --namespace AWS/Logs --metric-name IncomingBytes --dimensions Name=LogGroupName,Value="${LG}" \
  --statistic Sum --period 3600 --evaluation-periods 1 --threshold 26640000 \
  --comparison-operator GreaterThanThreshold --treat-missing-data notBreaching \
  --alarm-actions "${TOPIC_ARN}" --ok-actions "${TOPIC_ARN}" \
  --tags $(tags_kv observabilidad AC-7)
# Confirma en pantalla.
echo "  alarma AndysMotors-FinOps-Ingesta-Logs OK"

# =============================================================================
# 6. Dashboard unificado (plantilla generada por scripts/generar_dashboards.py)
# =============================================================================
# Mensaje de avance.
echo "[6/6] Dashboard ${DASH}"
# Archivo temporal con las variables reemplazadas.
CUERPO="$(mktemp)"
# Reemplaza ${AWS_REGION}, ${ACCOUNT_ID} e ${INSTANCE_ID} en la plantilla (sed, sin depender de envsubst).
sed -e "s|\${AWS_REGION}|${AWS_REGION}|g" -e "s|\${ACCOUNT_ID}|${ACCOUNT_ID}|g" -e "s|\${INSTANCE_ID}|${INSTANCE_ID}|g" \
  "${RAIZ}/cloudwatch/dashboard-unificado.json" > "${CUERPO}"
# Crea o reemplaza el dashboard.
aws cloudwatch put-dashboard --dashboard-name "${DASH}" --dashboard-body "file://${CUERPO}"
# PutDashboard no acepta tags: se etiquetan después (el ARN de dashboard no lleva región).
# shellcheck disable=SC2046  # separación en palabras de tags_kv
aws cloudwatch tag-resource --resource-arn "arn:aws:cloudwatch::${ACCOUNT_ID}:dashboard/${DASH}" --tags $(tags_kv observabilidad AC-4)
# Borra el temporal.
rm -f "${CUERPO}"

# Resumen final con el estado de las alarmas (evidencia para el README).
echo "Listo. Estado de alarmas:"
# Tabla con nombre y estado (OK / INSUFFICIENT_DATA antes de simular).
aws cloudwatch describe-alarms --alarm-name-prefix AndysMotors- --query 'MetricAlarms[].[AlarmName,StateValue]' --output table
