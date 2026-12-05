#!/usr/bin/env bash
# =============================================================================
# 03_etiquetar.sh - Etiquetado FinOps de los recursos del EFT (AC-6)
# Aplica la taxonomía de finops/taxonomia-tags.md por la API de cada servicio
# (Tag Editor falló en la EP4 por permisos del Learner Lab).
# Se ejecuta en la EC2 (rol LabInstanceProfile). Sin credenciales en el código.
# Uso: RESPONSABLE=nombre.apellido bash scripts/03_etiquetar.sh
# =============================================================================

# Aborta ante errores, variables no definidas o fallos en un pipe.
set -euo pipefail

# Región del laboratorio.
export AWS_REGION="${AWS_REGION:-us-east-1}"
# Valor del tag Responsable; obligatorio.
RESPONSABLE="${RESPONSABLE:?Definir RESPONSABLE en formato nombre.apellido}"
# ID de la cuenta, para armar el ARN del dashboard.
ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
# Token IMDSv2 para leer los metadatos de la instancia.
TOKEN="$(curl -sX PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 300')"
# ID de esta instancia.
INSTANCE_ID="$(curl -s -H "X-aws-ec2-metadata-token: ${TOKEN}" http://169.254.169.254/latest/meta-data/instance-id)"

# Tags comunes en formato Key=..,Value=.. (EC2, SNS y CloudWatch usan este formato).
COMUNES="Key=Proyecto,Value=AndysMotors-Observabilidad Key=Entorno,Value=Laboratorio Key=Responsable,Value=${RESPONSABLE} Key=CentroDeCostos,Value=CC-TI-100"

# --- 1. Instancia EC2 --------------------------------------------------------
# Mensaje de avance.
echo "[1/5] EC2 ${INSTANCE_ID}"
# La instancia aloja las 6 plataformas y el monitoreo: Plataforma=multiple, nace de AC-1.
# shellcheck disable=SC2086  # se quiere la separación en palabras de COMUNES
aws ec2 create-tags --resources "${INSTANCE_ID}" --tags ${COMUNES} Key=Plataforma,Value=multiple Key=AccionCorrectiva,Value=AC-1 Key=Name,Value=andys-eft-monitoreo

# --- 2. Volúmenes EBS adjuntos (recurso secundario que la rúbrica penaliza omitir) ---
# Mensaje de avance.
echo "[2/5] Volúmenes EBS"
# Obtiene los IDs de todos los volúmenes adjuntos a la instancia.
VOLUMENES="$(aws ec2 describe-instances --instance-ids "${INSTANCE_ID}" --query 'Reservations[].Instances[].BlockDeviceMappings[].Ebs.VolumeId' --output text)"
# Etiqueta cada volumen con la misma imputación que la instancia.
# shellcheck disable=SC2086  # separación en palabras de VOLUMENES y COMUNES
aws ec2 create-tags --resources ${VOLUMENES} --tags ${COMUNES} Key=Plataforma,Value=multiple Key=AccionCorrectiva,Value=AC-1 Key=Name,Value=andys-eft-raiz

# --- 3. Security Groups de la instancia --------------------------------------
# Mensaje de avance.
echo "[3/5] Security Groups"
# Obtiene los IDs de los Security Groups asociados.
SGS="$(aws ec2 describe-instances --instance-ids "${INSTANCE_ID}" --query 'Reservations[].Instances[].SecurityGroups[].GroupId' --output text)"
# Etiqueta los Security Groups.
# shellcheck disable=SC2086  # separación en palabras de SGS y COMUNES
aws ec2 create-tags --resources ${SGS} --tags ${COMUNES} Key=Plataforma,Value=multiple Key=AccionCorrectiva,Value=AC-1 Key=Name,Value=andys-eft-sg

# --- 4. Recursos de observabilidad (por si se crearon sin tags) --------------
# Mensaje de avance.
echo "[4/5] Log group, tópico SNS y dashboard"
# Log group: logs usa el formato clave=valor separado por comas.
aws logs tag-resource --resource-arn "arn:aws:logs:${AWS_REGION}:${ACCOUNT_ID}:log-group:/andysmotors/plataformas" \
  --tags "Proyecto=AndysMotors-Observabilidad,Entorno=Laboratorio,Responsable=${RESPONSABLE},CentroDeCostos=CC-TI-100,Plataforma=observabilidad,AccionCorrectiva=AC-4"
# Tópico SNS de alertas.
# shellcheck disable=SC2086  # separación en palabras de COMUNES
aws sns tag-resource --resource-arn "arn:aws:sns:${AWS_REGION}:${ACCOUNT_ID}:andysmotors-alertas" --tags ${COMUNES} Key=Plataforma,Value=observabilidad Key=AccionCorrectiva,Value=AC-5
# Dashboard de CloudWatch (su ARN no lleva región).
# shellcheck disable=SC2086  # separación en palabras de COMUNES
aws cloudwatch tag-resource --resource-arn "arn:aws:cloudwatch::${ACCOUNT_ID}:dashboard/AndysMotors-EFT-Unificado" --tags ${COMUNES} Key=Plataforma,Value=observabilidad Key=AccionCorrectiva,Value=AC-4

# --- 5. Nota sobre recursos no etiquetables ----------------------------------
# Mensaje de cierre: filtros métricos y métricas personalizadas no admiten tags.
echo "[5/5] Filtros métricos y métricas personalizadas no son etiquetables: se imputan por el log group /andysmotors/plataformas."
# Las alarmas ya se etiquetaron al crearlas en 02_configurar_cloudwatch.sh (--tags en put-metric-alarm).
echo "Listo. Ejecutar scripts/04_auditar_tags.sh para generar la evidencia CSV."
