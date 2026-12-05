#!/usr/bin/env python3
# =============================================================================
# medir_mttd.py - Mide el MTTD de la solución contra el INC-2026-1114 (188 min)
# Entradas:
#   --bitacora  evidencias/bitacora/bitacora_incidente_<marca>.csv (simular_incidente.py)
#   --historial evidencias/alarm_history.json (aws cloudwatch describe-alarm-history)
#   --prometheus URL de Prometheus (por defecto http://localhost:9090)
# Salida: evidencias/mttd_resultados.csv
# Para cada escenario se toma la hora UTC del "ON" en la bitácora y se busca:
#   a) el primer instante en que la expresión de detección se cumple en Prometheus, más el "for:" de la alerta;
#   b) la primera transición a ALARM de la alarma de CloudWatch asociada.
# Solo biblioteca estándar. Uso: python3 scripts/medir_mttd.py --bitacora ... --historial ...
# =============================================================================

# argparse lee los argumentos de línea de comandos.
import argparse
# csv lee la bitácora y escribe el resultado.
import csv
# json lee el historial de alarmas y las respuestas de Prometheus.
import json
# urllib consulta la API HTTP de Prometheus sin instalar dependencias.
import urllib.parse
# request hace la petición HTTP.
import urllib.request
# datetime convierte y resta horas.
from datetime import datetime, timedelta, timezone
# Path maneja rutas de archivos.
from pathlib import Path

# MTTD del incidente real según el post-mortem: 3 h 08 min.
MTTD_POSTMORTEM_MIN = 188
# Factor de aceleración por defecto de simular_incidente.py (--velocidad 6.0).
VELOCIDAD_DEFECTO = 6.0
# Ventana de búsqueda después del ON (15 minutos reales).
VENTANA = timedelta(minutes=15)

# Expresión de detección (Prometheus), alarma asociada (CloudWatch) y "for:" de la alerta (segundos) por escenario (blueprint §8).
# El "for:" se suma al instante en que la expresión se cumple: la alerta solo dispara cuando la condición se sostiene ese tiempo
# (valores de monitoring/prometheus/rules/andys-alertas.yml); sin sumarlo, el MTTD de Prometheus quedaría subestimado.
DETECCION = {
    # Agenda que acepta sin guardar: éxito bajo el SLA de 98 % (for: 30s).
    "agenda_silenciosa": ("negocio:agenda_exito:ratio_rate1m < 0.98", "AndysMotors-Agenda-Silenciosa", 30),
    # Base de datos lenta: 3 de las 4 plataformas con BD sobre 0,5 s de p95 (for: 1m).
    "db_lenta": ('count(servicio:http_latencia_p95:1m{servicio=~"stock|agenda|crm|pagos"} > 0.5) >= 3', None, 60),
    # Proveedor externo lento: p95 de la dependencia sobre 2 s (for: 30s).
    "gateway_lento": ('destino:dependencia_latencia_p95:1m{destino="gateway-externo"} > 2', "AndysMotors-Pagos-Lentos", 30),
    # CRM huérfano: vinculación bajo 98 % (for: 30s).
    "crm_huerfano": ("negocio:crm_vinculacion:ratio_rate5m < 0.98", "AndysMotors-CRM-Oportunidades-Huerfanas", 30),
    # Rechazos del proveedor: pagos fallidos sobre 10 % (for: 1m).
    "gateway_rechazos": ("negocio:pagos_fallidos:ratio_rate5m > 0.10", "AndysMotors-Pagos-Fallidos", 60),
}


# Convierte un texto ISO 8601 (con o sin zona) a datetime en UTC.
def a_utc(texto):
    # fromisoformat no acepta la "Z" final en Python 3.9; se reemplaza por +00:00.
    dt = datetime.fromisoformat(texto.strip().replace("Z", "+00:00"))
    # Si no trae zona, se asume UTC (la bitácora la escribe en UTC en hora_real_utc).
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# Lee la bitácora y devuelve {escenario: hora_utc_del_primer_ON}.
def leer_inicios(ruta_bitacora):
    # Diccionario de resultados.
    inicios = {}
    # Abre el CSV en UTF-8.
    with open(ruta_bitacora, encoding="utf-8") as f:
        # Recorre cada fila como diccionario por nombre de columna.
        for fila in csv.DictReader(f):
            # Solo interesan las acciones que encienden una falla.
            if fila.get("accion", "").strip().upper() == "ON" and fila.get("escenario"):
                # Se guarda la primera aparición de cada escenario.
                inicios.setdefault(fila["escenario"].strip(), a_utc(fila["hora_real_utc"]))
    # Devuelve los inicios encontrados.
    return inicios


# Busca en Prometheus el primer instante en que la expresión devuelve datos.
def primera_deteccion_prometheus(url_base, expr, desde):
    # Parámetros de query_range: paso de 5 s dentro de la ventana de búsqueda.
    params = urllib.parse.urlencode({
        # Expresión de detección (devuelve series solo cuando se cumple la condición).
        "query": expr,
        # Inicio de la búsqueda (hora del ON) en segundos epoch.
        "start": desde.timestamp(),
        # Fin de la búsqueda.
        "end": (desde + VENTANA).timestamp(),
        # Resolución de 5 s.
        "step": "5",
    })
    # Petición HTTP a la API de Prometheus.
    with urllib.request.urlopen(f"{url_base}/api/v1/query_range?{params}", timeout=30) as r:
        # Se decodifica la respuesta JSON.
        resultado = json.load(r)["data"]["result"]
    # Se juntan los timestamps de todas las series devueltas.
    tiempos = [float(ts) for serie in resultado for ts, _ in serie["values"]]
    # El primero es el instante de detección; None si nunca se cumplió.
    return datetime.fromtimestamp(min(tiempos), tz=timezone.utc) if tiempos else None


# Lee alarm_history.json y devuelve {alarma: [horas UTC de transición a ALARM]}.
def leer_transiciones(ruta_historial):
    # Si no se pasó historial, no hay datos de CloudWatch.
    if not ruta_historial:
        # Diccionario vacío.
        return {}
    # Carga el JSON exportado con describe-alarm-history.
    items = json.loads(Path(ruta_historial).read_text(encoding="utf-8"))["AlarmHistoryItems"]
    # Diccionario de resultados.
    transiciones = {}
    # Recorre cada evento del historial.
    for it in items:
        # Solo cambios de estado cuyo destino es ALARM.
        if it.get("HistoryItemType") == "StateUpdate" and "to ALARM" in it.get("HistorySummary", ""):
            # Agrega la hora del cambio a la lista de esa alarma.
            transiciones.setdefault(it["AlarmName"], []).append(a_utc(it["Timestamp"]))
    # Devuelve las transiciones.
    return transiciones


# Diferencia en segundos o None si falta alguna de las dos horas.
def segundos(inicio, fin):
    # Resta solo si existe la detección.
    return round((fin - inicio).total_seconds()) if fin else None


# Punto de entrada.
def main():
    # Definición de argumentos.
    ap = argparse.ArgumentParser(description="Mide el MTTD por escenario del INC-2026-1114 simulado.")
    # Bitácora del simulador (obligatoria).
    ap.add_argument("--bitacora", required=True)
    # Historial de alarmas de CloudWatch (opcional).
    ap.add_argument("--historial")
    # URL de Prometheus.
    ap.add_argument("--prometheus", default="http://localhost:9090")
    # Velocidad usada en la simulación.
    ap.add_argument("--velocidad", type=float, default=VELOCIDAD_DEFECTO)
    # Archivo de salida.
    ap.add_argument("--salida", default="evidencias/mttd_resultados.csv")
    # Se leen los argumentos.
    args = ap.parse_args()

    # Inicios de cada escenario según la bitácora.
    inicios = leer_inicios(args.bitacora)
    # Transiciones a ALARM según CloudWatch.
    transiciones = leer_transiciones(args.historial)
    # Filas del resultado.
    filas = []
    # Se evalúa cada escenario conocido.
    for escenario, (expr, alarma, for_s) in DETECCION.items():
        # Hora del ON; si el escenario no aparece en la bitácora, se omite.
        on = inicios.get(escenario)
        # Escenario ausente.
        if not on:
            # Se salta.
            continue
        # Primera detección en Prometheus.
        det_prom = primera_deteccion_prometheus(args.prometheus, expr, on)
        # Suma el "for:" de la alerta: es el instante en que Prometheus realmente la dispara.
        det_prom = det_prom + timedelta(seconds=for_s) if det_prom else None
        # Primera transición a ALARM posterior al ON (dentro de la ventana).
        det_cw = min((t for t in transiciones.get(alarma, []) if on <= t <= on + VENTANA), default=None) if alarma else None
        # MTTD en segundos reales de cada plano.
        s_prom, s_cw = segundos(on, det_prom), segundos(on, det_cw)
        # Mejor (menor) MTTD disponible para la comparación.
        mejor = min(x for x in (s_prom, s_cw) if x is not None) if (s_prom is not None or s_cw is not None) else None
        # Equivalente en minutos del incidente (cota pesimista: el pipeline no se acelera).
        equivalente = round(mejor * args.velocidad / 60, 1) if mejor is not None else None
        # Fila de resultado.
        filas.append({
            # Escenario del simulador.
            "escenario": escenario,
            # Hora del ON.
            "on_utc": on.isoformat(),
            # Hora de detección en Prometheus.
            "deteccion_prom_utc": det_prom.isoformat() if det_prom else "",
            # MTTD de Prometheus en segundos.
            "mttd_prom_s": s_prom if s_prom is not None else "",
            # Alarma de CloudWatch asociada.
            "alarma": alarma or "(solo Prometheus)",
            # Hora de la transición a ALARM.
            "alarma_utc": det_cw.isoformat() if det_cw else "",
            # MTTD de CloudWatch en segundos.
            "mttd_cw_s": s_cw if s_cw is not None else "",
            # Hora del correo SNS: se completa a mano desde la cabecera del correo.
            "correo_sns_utc": "",
            # Minutos equivalentes del incidente.
            "mttd_equivalente_incidente_min": equivalente if equivalente is not None else "",
            # Referencia del post-mortem.
            "mttd_postmortem_min": MTTD_POSTMORTEM_MIN,
            # Cuántas veces más rápido que el incidente real.
            "mejora_x": round(MTTD_POSTMORTEM_MIN / equivalente, 1) if equivalente else "",
        })

    # Ruta de salida.
    salida = Path(args.salida)
    # Crea la carpeta si no existe.
    salida.parent.mkdir(parents=True, exist_ok=True)
    # Escribe el CSV con cabecera.
    with open(salida, "w", newline="", encoding="utf-8") as f:
        # Columnas en el orden de la primera fila (o lista vacía).
        escritor = csv.DictWriter(f, fieldnames=list(filas[0].keys()) if filas else ["escenario"])
        # Cabecera.
        escritor.writeheader()
        # Filas.
        escritor.writerows(filas)
    # Muestra el resultado en pantalla.
    for fila in filas:
        # Una línea por escenario.
        print(f"{fila['escenario']:18} Prometheus {fila['mttd_prom_s']!s:>5} s | CloudWatch {fila['mttd_cw_s']!s:>5} s | x{fila['mejora_x']}")
    # Indica dónde quedó el CSV.
    print(f"Resultado: {salida}")


# Ejecuta main() solo si el archivo se llama directamente.
if __name__ == "__main__":
    # Llamada principal.
    main()
