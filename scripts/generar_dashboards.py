#!/usr/bin/env python3
# =============================================================================
# generar_dashboards.py - Genera los JSON de los dashboards (EFT ADY1103)
#   grafana/dashboards/01-infraestructura.json   (AC-1, lenguaje técnico)
#   grafana/dashboards/02-negocio.json           (AC-2, lenguaje ejecutivo)
#   grafana/dashboards/03-costos-perdidas.json   (AC-3, lenguaje gerencial)
#   cloudwatch/dashboard-unificado.json          (AC-4, plantilla con ${VARIABLES})
# Motivo: JSON no admite comentarios. Este script es la fuente comentada línea
# por línea; los JSON son su salida y no se editan a mano.
# Uso: python3 scripts/generar_dashboards.py   (solo biblioteca estándar)
# =============================================================================

# json serializa los diccionarios de Python al formato que importa Grafana/CloudWatch.
import json
# pathlib arma rutas que funcionan igual en Windows y en Linux.
from pathlib import Path

# Carpeta raíz del repositorio (este archivo vive en <raiz>/scripts/).
RAIZ = Path(__file__).resolve().parent.parent
# Carpeta de salida de los dashboards de Grafana.
SALIDA_GRAFANA = RAIZ / "grafana" / "dashboards"
# Carpeta de salida del dashboard de CloudWatch.
SALIDA_CW = RAIZ / "cloudwatch"

# Referencia al datasource de Prometheus creado por provisioning (uid fijo).
DS = {"type": "prometheus", "uid": "prometheus"}

# Filtro común para excluir tráfico que no es de clientes (scrape, health check y panel de fallas).
F = 'route!~"/metrics|/health|/admin/fallas"'

# Paleta del semáforo de 4 niveles derivada de SLO/SLA (blueprint §3).
VERDE, AMARILLO, NARANJA, ROJO = "green", "yellow", "orange", "red"

# Mapeo de valores para mostrar las sucursales con tilde (la app las emite sin tilde).
MAPEO_SUCURSALES = [{
    # Tipo de mapeo: valor exacto a texto.
    "type": "value",
    # Cada clave es el valor crudo y "text" es lo que se muestra.
    "options": {
        # Maipú con tilde.
        "Maipu": {"text": "Maipú"},
        # Concepción con tilde.
        "Concepcion": {"text": "Concepción"},
        # Viña del Mar con eñe.
        "Vina del Mar": {"text": "Viña del Mar"},
    },
}]


# Construye los umbrales de Grafana a partir de una lista [(valor, color), ...].
def umbrales(pasos, base=VERDE):
    # El primer paso siempre tiene value None (es el color "desde menos infinito").
    lista = [{"color": base, "value": None}]
    # Se agrega cada corte en orden ascendente.
    for valor, color in pasos:
        # Cada corte cambia el color desde ese valor hacia arriba.
        lista.append({"color": color, "value": valor})
    # Modo absoluto: los cortes son valores reales, no porcentajes del rango.
    return {"mode": "absolute", "steps": lista}


# Umbrales para SLI donde "más alto es mejor" (disponibilidad, éxito): rojo abajo, verde arriba.
def umbrales_invertidos(rojo_hasta, naranja_hasta, amarillo_hasta=None):
    # Se parte en rojo (bajo el SLA).
    pasos = [{"color": ROJO, "value": None}]
    # Desde el SLA hasta el SLO: naranja.
    pasos.append({"color": NARANJA, "value": rojo_hasta})
    # Si hay meta interna, el tramo SLO..meta es amarillo y luego verde.
    if amarillo_hasta is not None:
        # Tramo amarillo: cumple el SLO pero no la meta interna EP1.
        pasos.append({"color": AMARILLO, "value": naranja_hasta})
        # Tramo verde: cumple la meta interna.
        pasos.append({"color": VERDE, "value": amarillo_hasta})
    else:
        # Sin meta interna: sobre el SLO ya es verde.
        pasos.append({"color": VERDE, "value": naranja_hasta})
    # Devuelve el objeto de umbrales en modo absoluto.
    return {"mode": "absolute", "steps": pasos}


# Crea un "target" (consulta PromQL) de Grafana.
def q(expr, leyenda="", ref="A", instante=False, formato="time_series"):
    # Diccionario con los campos que Grafana espera en cada consulta.
    return {
        # Datasource de la consulta.
        "datasource": DS,
        # Expresión PromQL.
        "expr": expr,
        # Texto de la leyenda; admite {{label}}.
        "legendFormat": leyenda,
        # Identificador de la consulta dentro del panel (A, B, C...).
        "refId": ref,
        # True = consulta instantánea (un valor); False = rango (serie de tiempo).
        "instant": instante,
        # Consulta de rango cuando no es instantánea.
        "range": not instante,
        # "time_series" para gráficos, "table" para tablas y gráficos de barras por etiqueta.
        "format": formato,
    }


# Contador global para asignar ids únicos a los paneles.
_id = [0]


# Crea un panel genérico de Grafana.
def panel(titulo, tipo, consultas, x, y, w, h, unidad="short", umbral=None,
          descripcion="", opciones=None, custom=None, minimo=None, maximo=None,
          decimales=None, transformaciones=None, mapeos=None, overrides=None):
    # Se incrementa el id del panel.
    _id[0] += 1
    # Configuración por defecto de los campos del panel (unidad, ejes, umbrales).
    defaults = {
        # Unidad de Grafana (percentunit, s, currencyUSD, short...).
        "unit": unidad,
        # Umbrales de color; si no se indican, todo verde.
        "thresholds": umbral or umbrales([]),
        # El color de las series sigue los umbrales cuando corresponde.
        "color": {"mode": "thresholds"} if umbral else {"mode": "palette-classic"},
        # Mapeos de valores (por ejemplo sucursales con tilde).
        "mappings": mapeos or [],
        # Opciones específicas del tipo de panel (ejes, apilado, estilo de umbral).
        "custom": custom or {},
    }
    # Mínimo del eje o del indicador, si se definió.
    if minimo is not None:
        # Se fija el mínimo.
        defaults["min"] = minimo
    # Máximo del eje o del indicador, si se definió.
    if maximo is not None:
        # Se fija el máximo.
        defaults["max"] = maximo
    # Cantidad de decimales mostrados, si se definió.
    if decimales is not None:
        # Se fijan los decimales.
        defaults["decimals"] = decimales
    # Objeto del panel con su posición en la grilla de 24 columnas.
    return {
        # Identificador único.
        "id": _id[0],
        # Título visible.
        "title": titulo,
        # Tipo de visualización (stat, timeseries, gauge, bargauge, table, piechart...).
        "type": tipo,
        # Descripción que aparece en el ícono "i" del panel.
        "description": descripcion,
        # Datasource del panel.
        "datasource": DS,
        # Posición (x, y) y tamaño (w, h) en la grilla.
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        # Consultas del panel.
        "targets": consultas,
        # Configuración de campos.
        "fieldConfig": {"defaults": defaults, "overrides": overrides or []},
        # Opciones de la visualización.
        "options": opciones or {},
        # Transformaciones de datos (merge, reduce...).
        "transformations": transformaciones or [],
    }


# Opciones de eje y de dibujo de umbrales para series de tiempo.
def custom_ts(etiqueta_y, apilado=False, escala_log=False):
    # Diccionario "custom" de un panel timeseries.
    c = {
        # Título del eje Y (la pauta exige ejes rotulados).
        "axisLabel": etiqueta_y,
        # Los umbrales se dibujan como línea más área sombreada.
        "thresholdsStyle": {"mode": "line+area"},
        # Opacidad del relleno bajo la línea.
        "fillOpacity": 10,
        # Grosor de la línea.
        "lineWidth": 2,
        # Apilado normal o sin apilar.
        "stacking": {"mode": "normal" if apilado else "none", "group": "A"},
    }
    # Escala logarítmica opcional para comparar magnitudes muy distintas.
    if escala_log:
        # Escala log base 10.
        c["scaleDistribution"] = {"type": "log", "log": 10}
    # Devuelve la configuración.
    return c


# Opciones estándar para paneles stat (valor grande con color de fondo).
OPC_STAT = {
    # Toma el último valor no nulo.
    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
    # Pinta el fondo del panel según el umbral.
    "colorMode": "background",
    # Muestra una mini gráfica de tendencia.
    "graphMode": "area",
    # Alineación automática del texto.
    "justifyMode": "auto",
    # Muestra el valor (no el nombre).
    "textMode": "value",
}

# Opciones estándar para la leyenda de series de tiempo.
OPC_TS = {
    # Leyenda en tabla al pie con último valor y máximo.
    "legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "max"]},
    # Tooltip con todas las series al pasar el mouse.
    "tooltip": {"mode": "multi", "sort": "desc"},
}


# Variables de plantilla comunes a los dashboards de Grafana.
def variables(con_sucursal=False):
    # Lista de variables.
    lista = [{
        # Nombre de la variable ($plataforma).
        "name": "plataforma",
        # Etiqueta visible.
        "label": "Plataforma",
        # Tipo: consulta al datasource.
        "type": "query",
        # Datasource de la consulta.
        "datasource": DS,
        # Toma los valores del label "servicio" de las métricas HTTP.
        "query": {"query": "label_values(http_requests_total, servicio)", "refId": "V1"},
        # Se puede elegir más de una plataforma.
        "multi": True,
        # Incluye la opción "All".
        "includeAll": True,
        # Valor "All" como expresión regular que calza con todo.
        "allValue": ".*",
        # Selección inicial: todas.
        "current": {"text": "All", "value": "$__all"},
        # Refresca la lista al cargar el dashboard.
        "refresh": 1,
    }]
    # El dashboard de negocio agrega la variable de sucursal.
    if con_sucursal:
        # Variable $sucursal.
        lista.append({
            # Nombre de la variable.
            "name": "sucursal",
            # Etiqueta visible.
            "label": "Sucursal",
            # Tipo consulta.
            "type": "query",
            # Datasource.
            "datasource": DS,
            # Valores del label "sucursal" de la agenda.
            "query": {"query": "label_values(agendamientos_solicitados_total, sucursal)", "refId": "V2"},
            # Selección múltiple.
            "multi": True,
            # Incluye "All".
            "includeAll": True,
            # "All" como regex universal.
            "allValue": ".*",
            # Selección inicial: todas.
            "current": {"text": "All", "value": "$__all"},
            # Refresca al cargar.
            "refresh": 1,
        })
    # Devuelve el bloque "templating" de Grafana.
    return {"list": lista}


# Envuelve los paneles en un dashboard completo.
def dashboard(uid, titulo, paneles, con_sucursal=False, descripcion=""):
    # Objeto raíz del dashboard.
    return {
        # uid fijo para que los enlaces del README no cambien.
        "uid": uid,
        # Título visible.
        "title": titulo,
        # Descripción del dashboard.
        "description": descripcion,
        # Etiquetas para buscarlo en Grafana.
        "tags": ["andysmotors", "eft", "ady1103"],
        # Zona horaria UTC, igual que la bitácora del simulador.
        "timezone": "utc",
        # Refresco de 5 s para que la grabación del GIF muestre el cambio en vivo.
        "refresh": "5s",
        # Rango por defecto: última hora (se ajusta al intervalo de la simulación al grabar).
        "time": {"from": "now-1h", "to": "now"},
        # Versión del esquema de Grafana 11.
        "schemaVersion": 39,
        # Versión del contenido.
        "version": 1,
        # Tooltip compartido entre paneles (crosshair).
        "graphTooltip": 1,
        # Variables de plantilla.
        "templating": variables(con_sucursal),
        # Paneles del dashboard.
        "panels": paneles,
        # Anotaciones: se muestran las alertas de Grafana sobre los gráficos.
        "annotations": {"list": [{
            # Anotación integrada de Grafana.
            "builtIn": 1,
            # Datasource interno de anotaciones.
            "datasource": {"type": "grafana", "uid": "-- Grafana --"},
            # Habilitada.
            "enable": True,
            # Oculta en la lista de controles.
            "hide": True,
            # Color de la anotación.
            "iconColor": "rgba(0, 211, 255, 1)",
            # Nombre de la anotación.
            "name": "Annotations & Alerts",
            # Tipo de anotación.
            "type": "dashboard",
        }]},
    }


# =============================================================================
# Dashboard 1: Infraestructura (AC-1) - lenguaje técnico
# =============================================================================
def dash_infraestructura():
    # Se reinicia el contador de ids para este dashboard.
    _id[0] = 0
    # Lista de paneles.
    p = []
    # Panel 1 (stat): cuántos targets responden; si alguno cae, Prometheus está ciego.
    p.append(panel("Targets de scrape activos", "stat",
                   [q("count(up == 1)", "Activos", "A", True), q("count(up)", "Total", "B", True)],
                   0, 0, 4, 5, "short",
                   umbral=umbrales([]),
                   descripcion="Activos frente a total de targets. Si Activos < Total, revisar Status > Targets.",
                   opciones={**OPC_STAT, "textMode": "value_and_name", "graphMode": "none"},
                   overrides=[{
                       # Regla de color solo para la serie "Activos".
                       "matcher": {"id": "byName", "options": "Activos"},
                       # Se pinta rojo si hay menos de 9 targets activos (los obligatorios).
                       "properties": [{"id": "thresholds", "value": umbrales([(9, VERDE)], base=ROJO)}],
                   }]))
    # Panel 2 (time series apilada): CPU por modo para descartar saturación como causa.
    p.append(panel("CPU de la EC2 por modo (%)", "timeseries",
                   [q('100 * sum by (mode) (rate(node_cpu_seconds_total{mode!="idle"}[1m])) '
                      '/ scalar(count(count by (cpu) (node_cpu_seconds_total)))', "{{mode}}")],
                   4, 0, 10, 8, "percent",
                   umbral=umbrales([(70, AMARILLO), (85, ROJO)]),
                   descripcion="Uso de CPU por modo (user, system, iowait, steal). En el INC-2026-1114 la CPU no pasó de 46 %: la infraestructura no era la causa.",
                   opciones=OPC_TS, custom=custom_ts("% CPU", apilado=True), minimo=0, maximo=100))
    # Panel 3 (gauge): memoria usada; con t3.small el docente advierte OOM.
    p.append(panel("Memoria usada (%)", "gauge",
                   [q("100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)", "Memoria", instante=True)],
                   14, 0, 5, 8, "percent",
                   umbral=umbrales([(80, AMARILLO), (90, ROJO)]),
                   descripcion="Memoria usada de la EC2 t3.medium. Amarillo 80 %, rojo 90 %.",
                   opciones={"reduceOptions": {"calcs": ["lastNotNull"]}, "showThresholdMarkers": True},
                   minimo=0, maximo=100, decimales=1))
    # Panel 4 (bar gauge): disco raíz usado; logs y TSDB pueden llenarlo.
    p.append(panel("Disco raíz usado (%)", "bargauge",
                   [q('100 * (1 - node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs|overlay"} '
                      '/ node_filesystem_size_bytes{mountpoint="/",fstype!~"tmpfs|overlay"})', "Disco /", instante=True)],
                   19, 0, 5, 8, "percent",
                   umbral=umbrales([(70, AMARILLO), (85, ROJO)]),
                   descripcion="Uso del volumen raíz gp3. Amarillo 70 %, rojo 85 %.",
                   opciones={"reduceOptions": {"calcs": ["lastNotNull"]}, "orientation": "horizontal", "displayMode": "gradient"},
                   minimo=0, maximo=100))
    # Panel 8 en posición 0,5 (stat): plataformas con BD degradada (patrón db_lenta).
    p.append(panel("Plataformas con BD degradada", "stat",
                   [q('count(servicio:http_latencia_p95:1m{servicio=~"stock|agenda|crm|pagos"} > 0.5) or vector(0)', "Plataformas", instante=True)],
                   0, 5, 4, 3, "short",
                   umbral=umbrales([(2, AMARILLO), (3, ROJO)]),
                   descripcion="Cuántas de las 4 plataformas con base de datos superan 0,5 s de p95 al mismo tiempo. 3 o más = dependencia común degradada.",
                   opciones={**OPC_STAT, "graphMode": "none"}, minimo=0, maximo=4))
    # Panel 5 (time series): p95 por plataforma con semáforo 1 s / 2 s / 3 s.
    p.append(panel("Latencia p95 por plataforma (s)", "timeseries",
                   [q('servicio:http_latencia_p95:1m{servicio=~"$plataforma"}', "{{servicio}}")],
                   0, 8, 12, 9, "s",
                   umbral=umbrales([(1, AMARILLO), (2, NARANJA), (3, ROJO)]),
                   descripcion="p95 de 1 minuto. Verde ≤ 1 s (meta EP1), amarillo ≤ 2 s (SLO), naranja ≤ 3 s (SLA), rojo > 3 s. Interpolado: no hay bucket en 2 s ni 3 s.",
                   opciones=OPC_TS, custom=custom_ts("segundos (p95)"), minimo=0))
    # Panel 6 (time series): disponibilidad no-5xx con semáforo 99,9 / 99,5 / 99,0.
    p.append(panel("Disponibilidad no-5xx por plataforma (%)", "timeseries",
                   [q('servicio:http_disponibilidad:ratio_rate5m{servicio=~"$plataforma"}', "{{servicio}}")],
                   12, 8, 12, 9, "percentunit",
                   umbral=umbrales_invertidos(0.99, 0.995, 0.999),
                   descripcion="Fracción de respuestas que no son 5xx (5 min). Rojo < 99,0 % (SLA), naranja < 99,5 % (SLO), amarillo < 99,9 % (meta EP1). Pagos ronda 99,0 % por diseño del proveedor (1 % de 502).",
                   opciones=OPC_TS, custom=custom_ts("% no-5xx"), minimo=0.95, maximo=1, decimales=2))
    # Panel 7 (time series): p95 de dependencias para aislar al proveedor externo.
    p.append(panel("p95 de llamadas a dependencias (s)", "timeseries",
                   [q("topk(5, destino:dependencia_latencia_p95:1m)", "{{servicio}} → {{destino}}")],
                   0, 17, 12, 8, "s",
                   umbral=umbrales([(1, AMARILLO), (2, ROJO)]),
                   descripcion="Latencia de las llamadas salientes. Con gateway_lento, pagos → gateway-externo sube a 3–8 s sin que cambie la CPU.",
                   opciones=OPC_TS, custom=custom_ts("segundos (p95)"), minimo=0))
    # Panel 10 (state timeline): estado de los backends de HAProxy.
    p.append(panel("Backends de HAProxy (servidores activos)", "state-timeline",
                   [q('haproxy_backend_active_servers{proxy=~"bk_.*"}', "{{proxy}}")],
                   12, 17, 12, 8, "short",
                   umbral=umbrales([(1, VERDE)], base=ROJO),
                   descripcion="0 = backend sin servidores (rojo). Durante el INC-2026-1114 HAProxy se vio verde mientras el negocio fallaba.",
                   opciones={"showValue": "auto", "mergeValues": True, "rowHeight": 0.8},
                   mapeos=[{"type": "value", "options": {"0": {"text": "DOWN", "color": ROJO}, "1": {"text": "UP", "color": VERDE}}}]))
    # Panel 9 (table): resumen RED por plataforma con color de celda.
    p.append(panel("Estado RED por plataforma", "table",
                   [q('servicio:http_requests:rate1m{servicio=~"$plataforma"}', "", "A", True, "table"),
                    q('1 - servicio:http_disponibilidad:ratio_rate5m{servicio=~"$plataforma"}', "", "B", True, "table"),
                    q('servicio:http_latencia_p95:5m{servicio=~"$plataforma"}', "", "C", True, "table")],
                   0, 25, 24, 8, "short",
                   descripcion="Rate (req/s), Errors (% 5xx) y Duration (p95 5 min) por plataforma.",
                   opciones={"showHeader": True, "cellHeight": "sm"},
                   transformaciones=[
                       # Une las tres consultas en una sola tabla usando la columna "servicio".
                       {"id": "merge", "options": {}},
                       # Oculta la columna Time y renombra las columnas de valor.
                       {"id": "organize", "options": {
                           "excludeByName": {"Time": True},
                           "renameByName": {"Value #A": "Peticiones/s", "Value #B": "% 5xx", "Value #C": "p95 (s)", "servicio": "Plataforma"}}},
                   ],
                   overrides=[
                       # Columna de errores: porcentaje con fondo de color.
                       {"matcher": {"id": "byName", "options": "% 5xx"},
                        "properties": [{"id": "unit", "value": "percentunit"},
                                       {"id": "decimals", "value": 2},
                                       {"id": "custom.cellOptions", "value": {"type": "color-background"}},
                                       {"id": "thresholds", "value": umbrales([(0.001, AMARILLO), (0.005, NARANJA), (0.01, ROJO)])}]},
                       # Columna de latencia: segundos con fondo de color.
                       {"matcher": {"id": "byName", "options": "p95 (s)"},
                        "properties": [{"id": "unit", "value": "s"},
                                       {"id": "custom.cellOptions", "value": {"type": "color-background"}},
                                       {"id": "thresholds", "value": umbrales([(1, AMARILLO), (2, NARANJA), (3, ROJO)])}]},
                       # Columna de tasa: peticiones por segundo.
                       {"matcher": {"id": "byName", "options": "Peticiones/s"},
                        "properties": [{"id": "unit", "value": "reqps"}, {"id": "decimals", "value": 2}]},
                   ]))
    # Devuelve el dashboard completo.
    return dashboard("andys-infra", "Andys Motors · 1 Infraestructura", p,
                     descripcion="AC-1. Salud técnica de la EC2 y señales RED de las 6 plataformas.")


# =============================================================================
# Dashboard 2: Negocio (AC-2) - lenguaje ejecutivo
# =============================================================================
def dash_negocio():
    # Se reinicia el contador de ids.
    _id[0] = 0
    # Lista de paneles.
    p = []
    # Panel 1 (stat grande): éxito de la agenda, el SLI que nadie miraba el 14-nov.
    p.append(panel("¿Se guardan las visitas que agendan los clientes?", "stat",
                   [q("negocio:agenda_exito:ratio_rate1m", "Éxito agenda")],
                   0, 0, 8, 7, "percentunit",
                   umbral=umbrales_invertidos(0.98, 0.99, 0.995),
                   descripcion="Agendamientos guardados en BD / solicitados (1 min). SLO ≥ 99 %, SLA ≥ 98 %. El 14-nov cayó a 0 % durante 4 h 38 min sin ninguna alerta.",
                   opciones=OPC_STAT, minimo=0, maximo=1, decimales=1))
    # Panel 2 (time series): brecha entre lo que el sitio cree y lo que guarda la BD.
    p.append(panel("Visitas pedidas, \"confirmadas\" por el sitio y guardadas (por minuto)", "timeseries",
                   [q("60 * sum(rate(agendamientos_solicitados_total[1m]))", "Pedidas por clientes", "A"),
                    q('60 * sum(rate(visitas_agendadas_sitio_total{resultado="ok"}[1m]))', "Confirmadas por el sitio", "B"),
                    q("60 * sum(rate(agendamientos_confirmados_total[1m]))", "Guardadas en la BD", "C")],
                   8, 0, 16, 7, "short",
                   descripcion="Si 'Guardadas' se separa de 'Confirmadas por el sitio', el cliente recibió un OK falso (agenda silenciosa).",
                   opciones=OPC_TS, custom=custom_ts("visitas / min"), minimo=0))
    # Panel 3 (bar chart): visitas no guardadas por sucursal en el rango visible.
    p.append(panel("Visitas no guardadas por sucursal (rango visible)", "barchart",
                   [q('clamp_min(sum by (sucursal) (increase(agendamientos_solicitados_total{sucursal=~"$sucursal"}[$__range])) '
                      '- sum by (sucursal) (increase(agendamientos_confirmados_total{sucursal=~"$sucursal"}[$__range])), 0)',
                      "{{sucursal}}", instante=True, formato="table")],
                   0, 7, 12, 8, "short",
                   umbral=umbrales([(1, ROJO)]),
                   descripcion="Agendamientos aceptados pero no guardados, por sucursal. Cualquier valor > 0 es un cliente que llegará a una cita que no existe.",
                   opciones={"orientation": "horizontal", "xField": "sucursal", "showValue": "always",
                             "legend": {"showLegend": False}, "colorByField": "Value"},
                   transformaciones=[{"id": "organize", "options": {"excludeByName": {"Time": True}}}],
                   mapeos=MAPEO_SUCURSALES, custom={"axisLabel": "visitas no guardadas", "fillOpacity": 80}))
    # Panel 4 (gauge): vinculación de oportunidades en el CRM.
    p.append(panel("Oportunidades con cliente asignado (%)", "gauge",
                   [q("negocio:crm_vinculacion:ratio_rate5m", "Vinculación CRM", instante=True)],
                   12, 7, 6, 8, "percentunit",
                   umbral=umbrales_invertidos(0.98, 0.995),
                   descripcion="Oportunidades vinculadas a un cliente / creadas (5 min). Bajo 98 % hay vendedores sin a quién llamar.",
                   opciones={"reduceOptions": {"calcs": ["lastNotNull"]}, "showThresholdMarkers": True},
                   minimo=0, maximo=1, decimales=1))
    # Panel 5 (pie/donut): pagos por resultado en el rango visible.
    p.append(panel("Pagos por resultado (rango visible)", "piechart",
                   [q("sum by (resultado) (increase(pagos_total[$__range]))", "{{resultado}}", instante=True)],
                   18, 7, 6, 8, "short",
                   descripcion="Proporción de pagos aprobados, rechazados y con error del proveedor.",
                   opciones={"pieType": "donut", "reduceOptions": {"calcs": ["lastNotNull"]},
                             "legend": {"displayMode": "table", "placement": "right", "values": ["value", "percent"]}},
                   overrides=[
                       # Aprobado en verde.
                       {"matcher": {"id": "byName", "options": "aprobado"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": VERDE}}]},
                       # Rechazado en naranja.
                       {"matcher": {"id": "byName", "options": "rechazado"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": NARANJA}}]},
                       # Error en rojo.
                       {"matcher": {"id": "byName", "options": "error"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": ROJO}}]},
                   ]))
    # Panel 6 (stat): tasa de pagos fallidos.
    p.append(panel("Pagos fallidos (%)", "stat",
                   [q("negocio:pagos_fallidos:ratio_rate5m", "Pagos fallidos")],
                   0, 15, 6, 6, "percentunit",
                   umbral=umbrales([(0.06, AMARILLO), (0.10, ROJO)]),
                   descripcion="Rechazados + error / total (5 min). Lo normal es ~5 %. Sobre 10 % se dispara la alarma Pagos-Fallidos.",
                   opciones=OPC_STAT, minimo=0, maximo=1, decimales=1))
    # Panel 7 (stat): monto cobrado en el rango visible.
    p.append(panel("Monto cobrado (rango visible, CLP)", "stat",
                   [q("sum(increase(monto_transado_clp_total[$__range]))", "Monto cobrado", instante=True)],
                   6, 15, 6, 6, "currencyCLP",
                   descripcion="Suma de pagos aprobados en el rango del dashboard.",
                   opciones={**OPC_STAT, "colorMode": "value", "graphMode": "none"}, decimales=0))
    # Panel 8 (time series): pagos por resultado por minuto.
    p.append(panel("Pagos aprobados y fallidos por minuto", "timeseries",
                   [q("60 * sum by (resultado) (rate(pagos_total[1m]))", "{{resultado}}")],
                   12, 15, 12, 6, "short",
                   descripcion="Ritmo de pagos por resultado. gateway_rechazos hace crecer 'rechazado'; gateway_lento reduce el total.",
                   opciones=OPC_TS, custom=custom_ts("pagos / min"), minimo=0))
    # Devuelve el dashboard completo.
    return dashboard("andys-negocio", "Andys Motors · 2 Negocio", p, con_sucursal=True,
                     descripcion="AC-2. SLI de negocio: agenda, CRM y pagos, en lenguaje ejecutivo.")


# =============================================================================
# Dashboard 3: Costos y Pérdidas (AC-3) - lenguaje gerencial
# =============================================================================

# Pérdida por agenda en el rango visible (Q14).
Q14 = ("clamp_min(sum(increase(agendamientos_solicitados_total[$__range])) "
       "- sum(increase(agendamientos_confirmados_total[$__range])), 0) * scalar(negocio:valor_agendamiento_clp)")
# Pérdida por CRM en el rango visible (Q15).
Q15 = ("clamp_min(sum(increase(oportunidades_creadas_total[$__range])) "
       "- sum(increase(oportunidades_vinculadas_total[$__range])), 0) * scalar(negocio:valor_oportunidad_clp)")
# Pérdida por pagos en el rango visible con la fórmula del post-mortem 4.3 (Q16).
Q16 = ('clamp_min(sum(increase(pagos_total{resultado=~"rechazado|error"}[$__range])) '
       "- scalar(negocio:tasa_rechazo_normal) * sum(increase(pagos_total[$__range])), 0) "
       "* scalar(negocio:prob_abandono_pago) * scalar(negocio:valor_reserva_clp)")
# Pérdida total al ritmo actual en CLP por hora (Q17).
Q17 = "3600 * (perdida:agenda_clp:rate5m + perdida:crm_clp:rate5m + perdida:pagos_clp:rate5m)"
# Pérdida neta tras recontacto: factores del post-mortem 4.3 (Q18).
Q18 = (f"scalar(negocio:factor_no_recuperado_agenda) * ({Q14}) "
       f"+ scalar(negocio:factor_no_recontacto_crm) * ({Q15}) + ({Q16})")


def dash_costos():
    # Se reinicia el contador de ids.
    _id[0] = 0
    # Lista de paneles.
    p = []
    # Panel 1 (stat grande): pérdida bruta en el rango visible.
    p.append(panel("Pérdida estimada en el rango visible (CLP)", "stat",
                   [q(f"({Q14}) + ({Q15}) + ({Q16})", "Pérdida bruta", instante=True)],
                   0, 0, 8, 7, "currencyCLP",
                   umbral=umbrales([(1, ROJO)]),
                   descripcion="Agenda x CLP 279.720 + CRM x CLP 186.480 + exceso de pagos fallidos x 22 % x CLP 1.132.200 (post-mortem 4.2 y 4.3).",
                   opciones={**OPC_STAT, "graphMode": "none"}, decimales=0))
    # Panel 2 (stat): pérdida al ritmo actual en CLP por hora.
    p.append(panel("Pérdida al ritmo actual (CLP por hora)", "stat",
                   [q(Q17, "CLP/hora")],
                   8, 0, 8, 7, "currencyCLP",
                   umbral=umbrales([(1, AMARILLO), (279720, ROJO)]),
                   descripcion="Rojo desde el valor de 1 agendamiento perdido por hora (CLP 279.720).",
                   opciones=OPC_STAT, decimales=0))
    # Panel 5 (stat): pérdida neta tras recontacto.
    p.append(panel("Pérdida neta estimada tras recontacto (CLP)", "stat",
                   [q(Q18, "Pérdida neta", instante=True)],
                   16, 0, 8, 7, "currencyCLP",
                   umbral=umbrales([(1, NARANJA)]),
                   descripcion="Agenda x 0,5597 (272/486 no recuperados) + CRM x 0,40 (sin recontacto) + pagos.",
                   opciones={**OPC_STAT, "graphMode": "none"}, decimales=0))
    # Panel 3 (bar gauge horizontal): pérdida por causa.
    p.append(panel("Pérdida por causa (rango visible, CLP)", "bargauge",
                   [q(Q14, "Visitas falsas (agenda)", "A", True),
                    q(Q15, "Clientes sin vendedor (CRM)", "B", True),
                    q(Q16, "Reservas sin pagar (pagos)", "C", True)],
                   0, 7, 10, 8, "currencyCLP",
                   umbral=umbrales([(1, ROJO)]),
                   descripcion="Desglose de la pérdida bruta por falla de negocio.",
                   opciones={"reduceOptions": {"calcs": ["lastNotNull"]}, "orientation": "horizontal",
                             "displayMode": "gradient", "showUnfilled": True},
                   minimo=0, decimales=0))
    # Panel 4 (time series apilada): pérdida por minuto por causa.
    p.append(panel("Pérdida por minuto por causa (CLP/min)", "timeseries",
                   [q("60 * perdida:agenda_clp:rate5m", "Agenda", "A"),
                    q("60 * perdida:crm_clp:rate5m", "CRM", "B"),
                    q("60 * perdida:pagos_clp:rate5m", "Pagos", "C")],
                   10, 7, 14, 8, "currencyCLP",
                   descripcion="Ritmo de pérdida apilado. El área total es lo que la empresa pierde cada minuto que la falla sigue sin detectarse.",
                   opciones=OPC_TS, custom=custom_ts("CLP / minuto", apilado=True), minimo=0, decimales=0))
    # Panel 6 (table): costo mensual de la observabilidad por componente.
    p.append(panel("Costo mensual de la observabilidad (USD y CLP)", "table",
                   [q("finops:costo_mensual_usd", "", "A", True, "table"),
                    q("finops:costo_mensual_usd * scalar(finops:tipo_cambio_clp_usd)", "", "B", True, "table")],
                   0, 15, 10, 8, "short",
                   descripcion="Precios us-east-1 consultados el 2026-12-02 (blueprint §7.3). Total ≈ USD 45,50/mes.",
                   opciones={"showHeader": True, "footer": {"show": True, "reducer": ["sum"], "fields": ["USD/mes", "CLP/mes"]}},
                   transformaciones=[
                       # Une USD y CLP por la etiqueta "componente".
                       {"id": "merge", "options": {}},
                       # Deja solo componente y las dos columnas de valor, con nombres legibles.
                       {"id": "organize", "options": {
                           "excludeByName": {"Time": True, "__name__": True},
                           "renameByName": {"componente": "Componente", "Value #A": "USD/mes", "Value #B": "CLP/mes"}}},
                   ],
                   overrides=[
                       # Columna USD con moneda dólar.
                       {"matcher": {"id": "byName", "options": "USD/mes"}, "properties": [{"id": "unit", "value": "currencyUSD"}, {"id": "decimals", "value": 2}]},
                       # Columna CLP con moneda peso chileno.
                       {"matcher": {"id": "byName", "options": "CLP/mes"}, "properties": [{"id": "unit", "value": "currencyCLP"}, {"id": "decimals", "value": 0}]},
                   ]))
    # Panel 7 (bar chart, escala log): costo por hora frente a pérdida por hora.
    p.append(panel("Costo de observar vs. pérdida por no observar (CLP por hora)", "barchart",
                   [q("sum(finops:costo_mensual_usd) * scalar(finops:tipo_cambio_clp_usd) / 730", "Costo observabilidad", "A", True),
                    q("scalar(negocio:perdida_incidente_por_minuto_clp) * 60", "Pérdida/hora INC-2026-1114", "B", True),
                    q(Q17, "Pérdida/hora ahora", "C", True)],
                   10, 15, 8, 8, "currencyCLP",
                   descripcion="Escala logarítmica. ~CLP 59/h de observabilidad contra ~CLP 33,4 millones/h perdidos el 14-nov.",
                   opciones={"orientation": "horizontal", "showValue": "always", "legend": {"showLegend": False}},
                   transformaciones=[{"id": "reduce", "options": {"reducers": ["lastNotNull"]}}],
                   custom={"axisLabel": "CLP / hora", "scaleDistribution": {"type": "log", "log": 10}, "fillOpacity": 80},
                   decimales=0))
    # Panel 8 (stat): minutos de incidente que pagan un año de observabilidad.
    p.append(panel("Minutos de incidente que pagan 1 año de observabilidad", "stat",
                   [q("sum(finops:costo_mensual_usd) * 12 * scalar(finops:tipo_cambio_clp_usd) "
                      "/ scalar(negocio:perdida_incidente_por_minuto_clp)", "Minutos", instante=True)],
                   18, 15, 6, 8, "m",
                   umbral=umbrales([(15, ROJO)]),
                   descripcion="Costo anual de la solución / pérdida por minuto del INC-2026-1114 (CLP 556.991). Menos de 1 minuto de incidente paga el año.",
                   opciones={**OPC_STAT, "graphMode": "none"}, decimales=2))
    # Devuelve el dashboard completo.
    return dashboard("andys-costos", "Andys Motors · 3 Costos y Pérdidas", p,
                     descripcion="AC-3 y AC-7. Valorización en CLP de las fallas y costo de la observabilidad.")


# =============================================================================
# Dashboard unificado de CloudWatch (AC-4) - plantilla para envsubst
# ${AWS_REGION}, ${ACCOUNT_ID} e ${INSTANCE_ID} los reemplaza 02_configurar_cloudwatch.sh.
# =============================================================================

# Log group centralizado de las 6 plataformas.
LG = "/andysmotors/plataformas"
# Prefijo de ARN de alarmas para el widget de estado.
ARN_ALARMA = "arn:aws:cloudwatch:${AWS_REGION}:${ACCOUNT_ID}:alarm:"
# Nombres de las 6 alarmas del blueprint §5.4.
ALARMAS = ["AndysMotors-Agenda-Silenciosa", "AndysMotors-CRM-Oportunidades-Huerfanas",
           "AndysMotors-Pagos-Fallidos", "AndysMotors-Pagos-Lentos",
           "AndysMotors-Pipeline-Logs", "AndysMotors-FinOps-Ingesta-Logs"]
# Exclusión común de Logs Insights: ni health check, ni scrape, ni señal administrativa del laboratorio.
EXCL = 'ruta not in ["/health","/metrics"] and mensaje != "escenario de falla modificado"'


# Crea un widget de Logs Insights.
def w_log(titulo, consulta, x, y, w, h, vista="timeSeries"):
    # Estructura de un widget "log" de CloudWatch.
    return {"type": "log", "x": x, "y": y, "width": w, "height": h, "properties": {
        # Consulta con la fuente (log group) al inicio.
        "query": f"SOURCE '{LG}' | {consulta}",
        # Región de la consulta.
        "region": "${AWS_REGION}",
        # Título del widget.
        "title": titulo,
        # Forma de visualizar (timeSeries, bar, table).
        "view": vista,
    }}


# Crea un widget de métricas.
def w_met(titulo, metricas, x, y, w, h, vista="timeSeries", stat="Sum", periodo=60, anotaciones=None, rango=False):
    # Propiedades del widget de métricas.
    prop = {
        # Lista de métricas o expresiones.
        "metrics": metricas,
        # Región.
        "region": "${AWS_REGION}",
        # Título.
        "title": titulo,
        # Visualización.
        "view": vista,
        # Estadística por defecto.
        "stat": stat,
        # Período en segundos.
        "period": periodo,
        # Series sin apilar.
        "stacked": False,
    }
    # Líneas horizontales de umbral, si se pidieron.
    if anotaciones:
        # Se agregan como anotaciones horizontales.
        prop["annotations"] = {"horizontal": anotaciones}
    # Para valores únicos, el período abarca todo el rango del dashboard.
    if rango:
        # Sum sobre el rango completo.
        prop["setPeriodToTimeRange"] = True
    # Estructura del widget.
    return {"type": "metric", "x": x, "y": y, "width": w, "height": h, "properties": prop}


def dash_cloudwatch():
    # Lista de widgets.
    w = []
    # Widget 1 (texto): runbook y semáforo SLO/SLA.
    w.append({"type": "text", "x": 0, "y": 0, "width": 8, "height": 8, "properties": {"markdown": (
        "## Andys Motors · Runbook INC\n"
        "| SLI | SLO | SLA |\n|---|---|---|\n"
        "| Disponibilidad no-5xx | ≥ 99,5 % | ≥ 99,0 % |\n"
        "| Latencia p95 | ≤ 2 s | ≤ 3 s |\n"
        "| Éxito agenda | ≥ 99 % | ≥ 98 % |\n\n"
        "1. Mirar *Estado de alarmas*.\n"
        "2. Agenda-Silenciosa en ALARM: cada evento ≈ CLP 279.720. Escalar a Agenda.\n"
        "3. Revisar *Eventos críticos* y seguir el `request_id`.\n"
        "4. Confirmar en Grafana (dashboard Negocio).")}})
    # Widget 2 (alarma): estado de las 6 alarmas.
    w.append({"type": "alarm", "x": 8, "y": 0, "width": 8, "height": 4, "properties": {
        # ARN completo de cada alarma.
        "alarms": [ARN_ALARMA + a for a in ALARMAS],
        # Título.
        "title": "Estado de alarmas",
        # Ordena dejando arriba las que están en ALARM.
        "sortBy": "stateUpdatedTimestamp",
    }})
    # Widget 3 (valor único): eventos de negocio en el rango.
    w.append(w_met("Eventos de negocio en el rango", [
        ["AndysMotors", "AgendamientosDescartados", {"label": "Agenda descartados"}],
        ["AndysMotors", "OportunidadesSinCliente", {"label": "Oportunidades huérfanas"}],
        ["AndysMotors", "PagosFallidos", {"label": "Pagos fallidos"}],
        ["AndysMotors", "PagosLentos", {"label": "Pagos > 3 s"}],
        ["AndysMotors", "ErroresAplicacion", {"label": "Errores de aplicación"}],
    ], 16, 0, 8, 4, vista="singleValue", rango=True))
    # Widget 4 (serie): agendamientos descartados por minuto con línea en el umbral 1.
    w.append(w_met("Agendamientos descartados por minuto", [
        ["AndysMotors", "AgendamientosDescartados", {"label": "Descartados", "color": "#d62728"}],
    ], 8, 4, 8, 4, anotaciones=[{"label": "Umbral alarma (1)", "value": 1, "color": "#d62728"}]))
    # Widget 5 (metric math): tasa de pagos fallidos en %.
    w.append(w_met("Tasa de pagos fallidos (%)", [
        [{"expression": "100 * m1 / m2", "label": "Pagos fallidos %", "id": "e1"}],
        ["AndysMotors", "PagosFallidos", {"id": "m1", "visible": False}],
        ["AndysMotors", "PagosTotales", {"id": "m2", "visible": False}],
    ], 16, 4, 8, 4, anotaciones=[{"label": "Normal ~6 %", "value": 6, "color": "#ff7f0e"},
                                 {"label": "Alarma 10 %", "value": 10, "color": "#d62728"}]))
    # Widget 6 (metric math): pérdida estimada en CLP desde logs.
    w.append(w_met("Pérdida estimada desde logs (CLP por minuto)", [
        [{"expression": "m1 * 279720 + m2 * 186480", "label": "CLP perdidos", "id": "e1"}],
        ["AndysMotors", "AgendamientosDescartados", {"id": "m1", "visible": False}],
        ["AndysMotors", "OportunidadesSinCliente", {"id": "m2", "visible": False}],
    ], 0, 8, 12, 6))
    # Widget 7 (log): p95 por plataforma desde los logs.
    w.append(w_log("Latencia p95 por plataforma (ms, desde logs)",
                   f'filter mensaje = "peticion atendida" and {EXCL} | stats pct(duracion_ms, 95) as p95_ms by bin(1m), servicio',
                   12, 8, 12, 6))
    # Widget 8 (log): respuestas 5xx por plataforma.
    w.append(w_log("Respuestas 5xx por plataforma",
                   f'filter mensaje = "peticion atendida" and status >= 500 and {EXCL} | stats count(*) as e5xx by bin(1m), servicio',
                   0, 14, 12, 6))
    # Widget 9 (log, barras): agendamientos perdidos por sucursal.
    w.append(w_log("Agendamientos perdidos por sucursal",
                   'filter mensaje = "agendamiento descartado sin persistir" | stats count(*) as perdidos by sucursal | sort perdidos desc',
                   12, 14, 12, 6, vista="bar"))
    # Widget 10 (log, tabla): eventos críticos con request_id de ejemplo para la trazabilidad.
    w.append(w_log("Eventos críticos (warn y error)",
                   'filter nivel in ["warn","error"] and mensaje != "escenario de falla modificado" '
                   '| stats count(*) as eventos, min(@timestamp) as primero, max(@timestamp) as ultimo, '
                   'latest(request_id) as ejemplo by servicio, nivel, mensaje | sort eventos desc',
                   0, 20, 24, 6, vista="table"))
    # Widget 11 (eje doble): CPU verde mientras el negocio está rojo.
    w.append(w_met("CPU verde, negocio rojo", [
        ["AWS/EC2", "CPUUtilization", "InstanceId", "${INSTANCE_ID}", {"stat": "Average", "label": "CPU %"}],
        ["CWAgent", "mem_used_percent", "InstanceId", "${INSTANCE_ID}", {"stat": "Average", "label": "Memoria %"}],
        ["AndysMotors", "AgendamientosDescartados", {"yAxis": "right", "label": "Agenda descartados"}],
    ], 0, 26, 12, 6, periodo=300))
    # Widget 12 (metric math): costo de la API PutMetricData (método EP4).
    w.append(w_met("Costo API de métricas (USD, PutMetricData)", [
        [{"expression": "(m1 / 1000) * 0.01", "label": "USD", "id": "e1"}],
        ["AWS/Usage", "CallCount", "Type", "API", "Resource", "PutMetricData", "Service", "CloudWatch", "Class", "None",
         {"id": "m1", "visible": False, "stat": "Sum"}],
    ], 12, 26, 12, 6, periodo=3600))
    # Objeto raíz del dashboard de CloudWatch.
    return {"start": "-PT3H", "periodOverride": "inherit", "widgets": w}


# Escribe un diccionario como JSON con sangría y caracteres en español sin escapar.
def guardar(ruta, contenido):
    # Crea la carpeta si no existe.
    ruta.parent.mkdir(parents=True, exist_ok=True)
    # Escribe el archivo en UTF-8.
    ruta.write_text(json.dumps(contenido, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Informa qué archivo se generó.
    print(f"generado: {ruta.relative_to(RAIZ)}")


# Punto de entrada del script.
if __name__ == "__main__":
    # Dashboard de infraestructura.
    guardar(SALIDA_GRAFANA / "01-infraestructura.json", dash_infraestructura())
    # Dashboard de negocio.
    guardar(SALIDA_GRAFANA / "02-negocio.json", dash_negocio())
    # Dashboard de costos y pérdidas.
    guardar(SALIDA_GRAFANA / "03-costos-perdidas.json", dash_costos())
    # Dashboard unificado de CloudWatch (plantilla).
    guardar(SALIDA_CW / "dashboard-unificado.json", dash_cloudwatch())
