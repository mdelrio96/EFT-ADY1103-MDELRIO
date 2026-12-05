#!/usr/bin/env bash
# =============================================================================
# 04_auditar_tags.sh - Auditoría de cumplimiento de la taxonomía FinOps (AC-6)
# Lista los recursos de los tipos del proyecto (EC2, EBS, SG, log groups, SNS,
# alarmas) y verifica que tengan las 6 etiquetas obligatorias; el que no tiene
# Proyecto sale como "NO". Deja un CSV en evidencias/ (mismo método que la EP4).
# Uso: bash scripts/04_auditar_tags.sh
# =============================================================================

# Aborta ante errores, variables no definidas o fallos en un pipe.
set -euo pipefail

# Región del laboratorio.
export AWS_REGION="${AWS_REGION:-us-east-1}"
# Carpeta raíz del repositorio.
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
# Archivo de salida de la auditoría.
SALIDA="${RAIZ}/evidencias/auditoria_etiquetas.csv"
# Crea la carpeta de evidencias si no existe.
mkdir -p "$(dirname "${SALIDA}")"

# Consulta la API de etiquetado por TIPO de recurso (EC2, EBS, SG, Logs, SNS, CloudWatch), sin filtrar por el tag Proyecto:
# así un recurso que tenga otros tags pero no Proyecto aparece como incumplimiento en vez de quedar fuera de la auditoría.
# Limitación: la API solo conoce recursos que tienen o tuvieron algún tag; uno nunca etiquetado no aparece.
# El JSON pasa a Python para evaluar el cumplimiento sin depender de jq.
aws resourcegroupstaggingapi get-resources \
  --resource-type-filters ec2:instance ec2:volume ec2:security-group logs:log-group sns cloudwatch:alarm \
  --output json | python3 -c '
import csv, json, sys                                   # CSV de salida y lectura del JSON
OBLIGATORIAS = ["Proyecto", "Entorno", "Responsable",   # taxonomía de finops/taxonomia-tags.md
                "CentroDeCostos", "Plataforma", "AccionCorrectiva"]
recursos = json.load(sys.stdin)["ResourceTagMappingList"]   # lista de recursos etiquetados
cumplen = 0                                              # contador de recursos conformes
with open(sys.argv[1], "w", newline="", encoding="utf-8") as archivo:  # archivo CSV (se cierra al salir del bloque)
    escritor = csv.writer(archivo)                       # escritor de filas
    escritor.writerow(["Recurso", "Cumple", "Faltan", "Plataforma", "AccionCorrectiva"])  # cabecera
    for r in recursos:                                   # evalúa cada recurso
        tags = {t["Key"]: t["Value"] for t in r["Tags"]}     # diccionario clave -> valor
        faltan = [k for k in OBLIGATORIAS if k not in tags]  # claves ausentes
        cumplen += not faltan                            # suma si no falta ninguna
        escritor.writerow([r["ResourceARN"], "SI" if not faltan else "NO", ";".join(faltan),
                           tags.get("Plataforma", ""), tags.get("AccionCorrectiva", "")])
print(f"Recursos auditados: {len(recursos)} | Cumplen: {cumplen} | No cumplen: {len(recursos) - cumplen}")
' "${SALIDA}"

# Indica dónde quedó la evidencia.
echo "CSV de auditoría: ${SALIDA}"
