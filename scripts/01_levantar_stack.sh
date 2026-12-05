#!/usr/bin/env bash
# =============================================================================
# 01_levantar_stack.sh - Levanta el caso Andys Motors y el stack de monitoreo (AC-1)
# Se ejecuta en la EC2 t3.medium (Amazon Linux 2023) con Docker y Compose instalados.
# Uso: CASO_DIR=~/ADY1103-Activities/Casos/AndysMotors/demo bash scripts/01_levantar_stack.sh
# =============================================================================

# Aborta ante errores, variables no definidas o fallos dentro de un pipe.
set -euo pipefail

# Carpeta del entorno del caso (clon del repo docente); se puede sobrescribir.
CASO_DIR="${CASO_DIR:-$HOME/ADY1103-Activities/Casos/AndysMotors/demo}"
# Carpeta raíz de este repositorio.
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"

# --- 0. Precondición: .env con contraseña real de Grafana --------------------
# Exige el archivo .env (no se versiona) antes de levantar nada.
[ -f "${RAIZ}/monitoring/.env" ] || { echo "ERROR: copiar monitoring/.env.example a monitoring/.env y definir la contraseña" >&2; exit 1; }
# Rechaza el marcador de posición del ejemplo: dejaría Grafana con una contraseña pública en el puerto 3000.
if grep -q '<definir' "${RAIZ}/monitoring/.env"; then
  # Indica qué variable falta por definir.
  echo "ERROR: definir GF_ADMIN_PASSWORD en monitoring/.env (sigue el marcador de ejemplo)" >&2
  # Termina con error antes de crear cualquier recurso.
  exit 1
fi

# --- 1. Carpeta de logs compartida con el CloudWatch Agent -------------------
# Mensaje de avance.
echo "[1/5] Carpeta de logs /var/log/andysmotors"
# Crea la carpeta donde las 6 plataformas escriben <servicio>.log.
sudo mkdir -p /var/log/andysmotors

# --- 2. Entorno del caso (6 plataformas, Postgres y HAProxy) -----------------
# Mensaje de avance.
echo "[2/5] Entorno del caso en ${CASO_DIR}"
# Construye la imagen única que comparten las 6 plataformas.
docker build -t andys-motors:local "${CASO_DIR}/app"
# Levanta todos los servicios del caso en una sola máquina (perfil "todo").
docker compose -f "${CASO_DIR}/docker-compose.yml" --profile todo up -d

# --- 3. Verificación de la red del caso --------------------------------------
# Mensaje de avance.
echo "[3/5] Red Docker del caso"
# Prometheus se une a esta red como "external"; si no existe, el stack no arranca.
if ! docker network inspect demo_andys >/dev/null 2>&1; then
  # Explica la causa más probable (Compose antepone el nombre de la carpeta al de la red).
  echo "ERROR: no existe la red demo_andys. Revisar con: docker network ls | grep andys" >&2
  # Termina con error.
  exit 1
fi

# --- 4. Stack de monitoreo ---------------------------------------------------
# Mensaje de avance.
echo "[4/5] Prometheus, Grafana y node_exporter"
# Exige el archivo .env con la contraseña de Grafana (no se versiona).
[ -f "${RAIZ}/monitoring/.env" ] || { echo "ERROR: copiar monitoring/.env.example a monitoring/.env y definir la contraseña" >&2; exit 1; }
# Regenera los JSON de los dashboards desde su fuente comentada.
python3 "${RAIZ}/scripts/generar_dashboards.py"
# Levanta el stack de monitoreo.
docker compose -f "${RAIZ}/monitoring/docker-compose.yml" --env-file "${RAIZ}/monitoring/.env" up -d

# --- 5. Evidencia: estado de los targets -------------------------------------
# Mensaje de avance.
echo "[5/5] Esperando el primer ciclo de scrape (20 s)"
# Da tiempo a dos scrapes de 10 s.
sleep 20
# Lista cada target con su job y su salud (todos deben decir "up"); usa Python para no depender de jq.
curl -s http://localhost:9090/api/v1/targets | python3 -c '
import json, sys                                   # lectura del JSON de la API
datos = json.load(sys.stdin)["data"]["activeTargets"]  # targets activos
for t in datos:                                    # uno por línea
    print("%-20s %-45s %s" % (t["labels"]["job"], t["scrapeUrl"], t["health"]))
print("UP: %d/%d" % (sum(t["health"] == "up" for t in datos), len(datos)))  # resumen
'
