# Blueprint técnico EFT ADY1103: Andys Motors, INC-2026-1114 "Sábado de agendas fantasma"

> Documento de diseño para guardarlo en `docs/00-blueprint-eft.md`. Fecha de elaboración: 2026-12-02.
> Fuentes leídas: pauta EFT, `eft/README.md`, `eft/POST-MORTEM.md`, `eft/scripts/simular_incidente.py`, el código de `demo/` (`docker-compose.yml`, `borde/haproxy.cfg`, `app/src/lib/*.js`, `app/src/servicios/*.js`, `scripts/generar_trafico.py`), `manuales/01-un-servidor.md`, `infra/*.tf`, los artefactos de la EP3 (`prometheus.yaml`, `amazon-cloudwatch-agent.json`, dashboards, `filtros_metricos.json`, `alarmas.json`) y los de la EP4 (informe borrador, SCP, auditoría CSV). No se abrió `EA2/credenciales-lab.md` ni ningún PDF. `infra/terraform.tfvars` tampoco se abrió, porque puede contener contraseñas.
> Convenciones: **SUPUESTO** es un dato que no está en las fuentes y que el estudiante debe validar o justificar. **VERIFICAR** es algo que se comprueba en la instancia con un comando antes de darlo por cierto.

---

## 0. Hallazgos que cambian el diseño (sacados del código del caso)

Antes de diseñar se revisó el código. Estos hechos afectan las consultas, los umbrales y lo que se dirá en la defensa:

| # | Hallazgo | Archivo | Consecuencia en el diseño |
|---|---|---|---|
| H1 | Los valores de `sucursal` van **sin tildes**: `Santiago Centro`, `Providencia`, `Maipu`, `Concepcion`, `Vina del Mar` | `generar_trafico.py`, `db.js` | Las variables y filtros de Grafana usan estos valores. Para mostrar "Maipú" se usan *value mappings* |
| H2 | `http_requests_total` también cuenta `/metrics` (el scrape de Prometheus) y `/health` (el chequeo de HAProxy cada 5 s). Ambos pasan por el middleware | `servidor.js` | **Todas** las consultas RED excluyen `route=~"/metrics\|/health\|/admin/fallas"`. Sin ese filtro la disponibilidad sale inflada y la latencia aparece más baja de lo real |
| H3 | Los buckets del histograma son `…1, 2.5, 5, 10`. No hay bucket en 2 s ni en 3 s | `metrics.js` | El p95 en 2 s y 3 s se calcula por interpolación lineal y es aproximado. Se agrega un SLI complementario con `le="2.5"` |
| H4 | El proveedor externo devuelve **1 % de errores 502 por diseño** (`sorteo > 0.99`), y Pagos los convierte en 502 | `gateway.js`, `pagos.js` | La disponibilidad base de Pagos ronda el 99,0 %, así que **está bajo el SLO de 99,5 % incluso sin incidente**. Esto se documenta como hallazgo y no se oculta |
| H5 | Un rechazo de Pagos responde **402 (4xx)**, no 5xx | `pagos.js` | `gateway_rechazos` no afecta el SLI de disponibilidad. Se detecta con la métrica de negocio `pagos_total{resultado}` |
| H6 | `db_lenta` se inyecta **en la aplicación** (un `sleep` de 300 a 900 ms antes de cada consulta). PostgreSQL no se entera | `db.js` | Un `postgres_exporter` no mostraría nada. La señal es la subida de latencia simultánea en stock, crm y pagos. Esa subida deja el p95 cerca de 1 s, **bajo el SLO de 2 s**, así que hace falta un umbral de alerta temprana |
| H7 | Mientras `agenda_silenciosa` está activa, Agenda no consulta la base de datos. Por eso **no sube su latencia** durante `db_lenta` | `agenda.js` | La regla "BD transversal" pide 3 de las 4 plataformas que usan BD, no las 4 |
| H8 | `gateway_lento` (3 a 8 s) queda bajo el timeout de 10 s del cliente y el de 30 s de HAProxy, así que no genera 504 | `cliente.js`, `haproxy.cfg` | Se detecta solo por latencia, sobre todo con `dependencia_request_duration_seconds{destino="gateway-externo"}` |
| H9 | La EP4 cita los SLO **propios de la EP1**: disponibilidad 99,9 %, p95 ≤ 1 s y agendamiento 99,5 %. Son más exigentes que los corporativos del post-mortem (99,5 % / 2 s / 99 %) | `Informe_EP4_borrador.md` §2.1 | El post-mortem 2.3 pide contrastarlos. Se usan como **umbral interno de alerta temprana** (ver §3) |
| H10 | `simular_incidente.py` escribe `hora_real_local` con la zona horaria de la máquina. Amazon Linux 2023 usa **UTC** por defecto | `simular_incidente.py` | El MTTD se mide con `hora_real_utc` contra los timestamps UTC de CloudWatch y Prometheus |
| H11 | Estimación de volumen (**SUPUESTO**, a verificar con la bitácora y `trafico_*.log`): 6 req/s de base más 9 de campaña, con 7 % de agendamientos. Eso da unos 25 agendamientos por minuto antes de las 10:30 y unos 63 después. En los ~46 min reales de `agenda_silenciosa` se perderían unos **2.800 agendamientos simulados**, más que los 486 del post-mortem | `generar_trafico.py` | En la defensa no se comparan montos absolutos. La simulación sirve para demostrar la detección y el post-mortem para la proyección financiera (post-mortem §10) |
| H12 | El Terraform de referencia no incluye `gateway:8086` en `local.puertos`, usa `enable_monitoring = true` y `t3.micro` por defecto, y en topología "compacta" crea dos instancias | `locals.tf`, `variables.tf` | Se recomienda el **Manual 1 con t3.medium** y no ese Terraform. Si se usa Terraform: `enable_monitoring=false`, `instance_type="t3.medium"`, y agregar el 8086 |
| H13 | Los dashboards de CloudWatch **sí admiten tags**, pero solo con `cloudwatch tag-resource` después de crearlos. Su ARN no lleva región: `arn:aws:cloudwatch::<cuenta>:dashboard/<nombre>`. Los filtros métricos y las métricas personalizadas **no son etiquetables** | Docs AWS TagResource | El script de etiquetado incluye `tag-resource` para el dashboard. El informe explica que filtros y métricas se asignan por el log group |

---

## 1. Resumen y trazabilidad AC-1..AC-7

**Arquitectura elegida:** una sola EC2 `t3.medium` (Amazon Linux 2023, `LabInstanceProfile`, 20 GiB gp3) con el entorno del caso (8 contenedores), el stack de monitoreo (Prometheus, Grafana y node_exporter, 3 contenedores) y el CloudWatch Agent en el host. Desde ahí se usan los servicios administrados CloudWatch Logs, Metric Filters, Alarms, Dashboards y SNS.

**Por qué esta arquitectura:** es la que propone el docente, cabe en la cuota del Learner Lab y comparte la carpeta de logs. Los dos planos son complementarios. Prometheus y Grafana dan la vista en tiempo real de métricas de infraestructura, RED y negocio. CloudWatch es el plano administrado que **sobrevive a una caída de la instancia** y sostiene la alarma de negocio con notificación.

Esto es **contingencia y no alta disponibilidad**. La EC2 es un punto único de falla (SPOF) para la aplicación y para Prometheus/Grafana a la vez. La alarma de *heartbeat* de CloudWatch (§5.4) cubre la detección de esa caída. En producción se recomendaría separar el monitoreo (otra instancia, o Amazon Managed Prometheus/Grafana), pero eso queda fuera del alcance.

| AC | Acción (post-mortem §9) | Artefacto del repositorio | Requisito de la pauta (checklist / indicador de la rúbrica) | IL |
|---|---|---|---|---|
| AC-1 | Dashboard de Infraestructura | `monitoring/docker-compose.yml`, `monitoring/prometheus/prometheus.yml`, `monitoring/prometheus/rules/andys-recording.yml`, `grafana/dashboards/01-infraestructura.json`, consultas Q1–Q10 | Configuración de Prometheus (ind. 3, 5 %), ≥3 PromQL (ind. 4, 3 %), archivos comentados (ind. 5, 2 %), dashboards con semáforo (ind. 13) | 2.1, 2.2, 2.3, 1.3 |
| AC-2 | Dashboard de Negocio | `grafana/dashboards/02-negocio.json`, Q11–Q13 | Integración de tipos de monitoreo (ind. 1, 3 %), umbrales SLA (ind. 2, 3 %), ind. 13 (9 %) | 1.1, 1.2 |
| AC-3 | Dashboard de Costos y Pérdidas | `grafana/dashboards/03-costos-perdidas.json`, reglas `perdida:*` y `finops:*`, Q14–Q18 | Dashboard de costos (ind. 15, 8 %), FinOps (ind. 16, 8 %) | 4.1 |
| AC-4 | Logs centralizados y dashboard unificado | `cloudwatch/amazon-cloudwatch-agent.json`, `cloudwatch/dashboard-unificado.json`, `cloudwatch/logs-insights/*.query` | Dashboard unificado de CloudWatch (ind. 6, 5 %), trazabilidad (ind. 14, **18 %**) | 3.1, 3.3 |
| AC-5 | Alarma de negocio con SNS | `cloudwatch/metric-filters.json`, `cloudwatch/alarmas.json`, `scripts/02_configurar_cloudwatch.sh`, capturas en `evidencias/` | Alarma y notificación (ind. 7, 5 %), justificación de alertas (ind. 10, 9 %), trazabilidad (ind. 14) | 3.2 |
| AC-6 | Etiquetado FinOps | `finops/taxonomia-tags.md`, `scripts/03_etiquetar.sh`, `scripts/04_auditar_tags.sh`, `evidencias/auditoria_etiquetas.csv` | Taxonomía de tags (ind. 8, 2 %) | 4.2 |
| AC-7 | Proyección financiera | `finops/costo-observabilidad.csv`, `finops/proyeccion-roi.csv`, alarma FinOps de ingesta, README §4 FinOps | Proyección (ind. 9, 2 %), FinOps gerencial (ind. 16) | 4.1, 4.3 |

Estructura obligatoria del `README.md` y de dónde sale cada parte: Declaración de uso de IA (herramienta, propósito y prompts) → 1 Introducción (post-mortem §2.1) → 2 Planteamiento (post-mortem §3, §4.4 y §5, tabla de SLA/SLO afectados y contraste con la EP1 según H9) → 3 Objetivos (uno por AC) → 4 Desarrollo (§2 a §8 de este blueprint) → 5 Conclusiones (MTTD medido contra 3 h 08 min, y ROI).

---

## 2. Red Docker/Prometheus y árbol del repositorio

### 2.1 Decisión de red (se justifica en el README)

Hay tres alternativas para que Prometheus, corriendo en un contenedor, alcance las plataformas:

| Opción | Ventaja | Desventaja | Decisión |
|---|---|---|---|
| `network_mode: host` en Prometheus | Usa `localhost:808x` tal como lo documenta el docente | Pierde el aislamiento, publica el 9090 en todas las interfaces y no puede resolver nombres de servicio | Descartada |
| IP privada de la instancia | Funciona igual en uno o varios servidores | La IP depende de cada despliegue y queda escrita en el código | Descartada para un solo servidor |
| **Unir Prometheus a la red Docker del caso (externa) y a una red propia `monitoreo`** | Resolución por DNS de Docker (`agenda-api:8083`), sin publicar puertos extra y sin IP fijas en el código | Depende del nombre de la red de Compose | **Elegida** |

- Nombre de la red del caso: Compose antepone el nombre del proyecto, que es la carpeta `demo`, así que la red queda como **`demo_andys`** (**VERIFICAR** con `docker network ls | grep andys`).
- node_exporter corre con `network_mode: host` y `pid: host`, y monta `/` como `/host:ro,rslave`, para medir la CPU, la memoria, el disco y la **red real del host**. Prometheus lo alcanza en `host.docker.internal:9100` gracias a `extra_hosts: ["host.docker.internal:host-gateway"]`.
- Grafana solo está en la red `monitoreo` y consulta `http://prometheus:9090`.
- Puertos publicados: 9090 y 3000 solo hacia "Mi IP" en el Security Group. El 9100 no se abre en el SG.

### 2.2 Scrape targets

| job | target (DNS de Docker) | labels agregados | Qué aporta |
|---|---|---|---|
| `prometheus` | `localhost:9090` | — | Salud del propio Prometheus |
| `andys-plataformas` | `web-api:8081`, `stock-api:8082`, `agenda-api:8083`, `crm-api:8084`, `pagos-api:8085`, `gateway-externo:8086` | `plataforma=<web…gateway>` (en `static_configs.labels`). La aplicación ya emite `servicio` | RED, negocio y métricas de Node |
| `haproxy` | `haproxy:8404` (`/metrics`) | `rol=borde` | Estado de backends y 5xx vistos por el balanceador |
| `node` | `host.docker.internal:9100` | `instance=ec2-andys` (relabel) | CPU, memoria, disco y red de la EC2 |
| `grafana` (opcional) | `grafana:3000` | — | Salud de Grafana |

Etiquetas comunes que se agregan con `relabel_configs` en todos los jobs: `entorno="laboratorio"` y `proyecto="andysmotors"`.

Intervalos:
- `scrape_interval: 10s` y `scrape_timeout: 5s`. Diez segundos permiten ventanas `rate(...[1m])` con al menos 6 muestras. A velocidad x6, 10 s reales equivalen a 1 minuto del incidente.
- `evaluation_interval: 10s`.
- Retención (IL 2.1, "rotación de datos"): `--storage.tsdb.retention.time=15d` y `--storage.tsdb.retention.size=2GB`.

Esqueleto de `monitoring/prometheus/prometheus.yml` (en el repositorio va comentado línea por línea, ind. 5):

```yaml
global:
  scrape_interval: 10s        # 6 muestras por minuto: rate[1m] estable; a x6 equivale a 1 min del incidente
  scrape_timeout: 5s
  evaluation_interval: 10s    # frecuencia de las recording rules
rule_files:
  - /etc/prometheus/rules/*.yml
scrape_configs:
  - job_name: prometheus
    static_configs: [{ targets: ["localhost:9090"] }]
  - job_name: andys-plataformas      # las 6 plataformas del caso, red docker demo_andys
    metrics_path: /metrics
    static_configs:
      - { targets: ["web-api:8081"],         labels: { plataforma: web } }
      - { targets: ["stock-api:8082"],       labels: { plataforma: stock } }
      - { targets: ["agenda-api:8083"],      labels: { plataforma: agenda } }
      - { targets: ["crm-api:8084"],         labels: { plataforma: crm } }
      - { targets: ["pagos-api:8085"],       labels: { plataforma: pagos } }
      - { targets: ["gateway-externo:8086"], labels: { plataforma: gateway } }
  - job_name: haproxy                # exporter integrado de HAProxy 3.0
    static_configs: [{ targets: ["haproxy:8404"], labels: { rol: borde } }]
  - job_name: node                   # node_exporter en la red del host
    static_configs: [{ targets: ["host.docker.internal:9100"] }]
    relabel_configs:
      - { target_label: instance, replacement: ec2-andys }
```

Esqueleto de `monitoring/docker-compose.yml`:
- `prometheus` (`prom/prometheus:v3.x`, fijar el tag): redes `[monitoreo, demo_andys]`, `extra_hosts: host-gateway`, `mem_limit: 768m`, volumen `prometheus_data`.
- `grafana` (`grafana/grafana-oss:11.x`): red `monitoreo`, `mem_limit: 384m`, provisioning de datasource y dashboards montado en solo lectura, contraseña por `.env` (no se versiona; se deja `.env.example`).
- `node_exporter` (`prom/node-exporter:v1.x`): `network_mode: host`, `pid: host`, `--path.rootfs=/host`.
- `networks.demo_andys.external: true`.

Presupuesto de RAM de la t3.medium (4 GiB, **SUPUESTO**, VERIFICAR con `docker stats`): 6 aplicaciones Node (~600 MB), Postgres (~100 MB), HAProxy (~30 MB), Prometheus (≤768 MB), Grafana (≤384 MB), node_exporter (~20 MB), CloudWatch Agent (~100 MB) y el sistema operativo (~400 MB), en total unos 2,4 GB. cAdvisor queda como opcional y solo si sobra memoria.

### 2.3 Árbol del repositorio

```
andysmotors-eft/
├── README.md                         # informe técnico ejecutivo (estructura de la pauta)
├── docs/
│   ├── 00-blueprint-eft.md           # este documento
│   ├── arquitectura.drawio / .png
│   └── presentacion-ejecutiva.pptx
├── monitoring/
│   ├── docker-compose.yml            # prometheus, grafana, node_exporter (comentado)
│   ├── .env.example                  # GF_SECURITY_ADMIN_PASSWORD=<definir>
│   └── prometheus/
│       ├── prometheus.yml
│       └── rules/
│           ├── andys-recording.yml   # RED, negocio, pérdidas, parámetros económicos, FinOps
│           └── andys-alertas.yml     # opcional: reglas de alerta en Prometheus (sin Alertmanager)
├── grafana/
│   ├── provisioning/datasources/prometheus.yml
│   ├── provisioning/dashboards/dashboards.yml
│   └── dashboards/
│       ├── 01-infraestructura.json
│       ├── 02-negocio.json
│       └── 03-costos-perdidas.json
├── cloudwatch/
│   ├── amazon-cloudwatch-agent.json
│   ├── metric-filters.json
│   ├── alarmas.json
│   ├── dashboard-unificado.json      # plantilla con ${ACCOUNT_ID} y ${INSTANCE_ID}
│   └── logs-insights/                # una consulta por archivo
├── finops/
│   ├── taxonomia-tags.md
│   ├── costo-observabilidad.csv
│   └── proyeccion-roi.csv
├── scripts/
│   ├── 01_levantar_stack.sh
│   ├── 02_configurar_cloudwatch.sh   # log group, filtros, SNS, alarmas, dashboard (AWS CLI)
│   ├── 03_etiquetar.sh
│   ├── 04_auditar_tags.sh
│   ├── medir_mttd.py                 # bitácora + historial de alarmas + Prometheus → tabla de MTTD
│   └── 99_limpiar.sh
└── evidencias/
    ├── bitacora/                     # bitacora_incidente_<marca>.csv, trafico_*.log
    ├── gif/                          # infra, negocio, costos (antes, durante, después)
    ├── capturas/                     # Targets UP, PromQL, alarma en ALARM, correo SNS, tags
    ├── alarm_history.json
    └── mttd_resultados.csv
```

---

## 3. Umbrales por color derivados de SLO y SLA

Esquema de cuatro niveles. La rúbrica pide colores "basados en los SLA/SLO definidos". El nivel interno de la EP1 se agrega porque el SLO corporativo de 2 s **no detecta `db_lenta`** (H6) y la EP1 ya lo había fijado en 1 s.

| SLI (horario 09:00-19:00) | Verde (meta interna EP1) | Amarillo (alerta temprana: cumple el SLO) | Naranja (incumple el SLO, cumple el SLA) | Rojo (incumple el SLA) | Fuente |
|---|---|---|---|---|---|
| Disponibilidad no-5xx por plataforma | ≥ 99,9 % | 99,5 – 99,9 % | 99,0 – 99,5 % | < 99,0 % | Post-mortem 2.3 + EP1 |
| Latencia p95 por plataforma | ≤ 1 s | 1 – 2 s | 2 – 3 s | > 3 s | Post-mortem 2.3 + EP1 |
| Éxito de agenda (confirmados / solicitados) | ≥ 99,5 % | 99 – 99,5 % | 98 – 99 % | < 98 % | Post-mortem 2.3 + EP1 |

Indicadores derivados (**SUPUESTO**, justificados por analogía con los SLO del caso o por el comportamiento normal del simulador):

| Indicador | Verde | Amarillo | Rojo | Justificación |
|---|---|---|---|---|
| Vinculación de oportunidades en el CRM | ≥ 99,5 % | 98 – 99,5 % | < 98 % | Mismo criterio que la agenda. En operación normal el 100 % se vincula |
| Tasa de pagos fallidos (rechazado + error) | ≤ 6 % | 6 – 10 % | > 10 % | Lo normal es 4 % de rechazos (post-mortem 4.2) más ~1 % de errores del proveedor (H4) |
| p95 de la dependencia `gateway-externo` | ≤ 1 s | 1 – 2 s | > 2 s | Lo normal es 80–400 ms. Por encima de 2 s, Pagos ya no puede cumplir su SLO |
| CPU de la EC2 | < 70 % | 70 – 85 % | > 85 % | Práctica estándar (SUPUESTO). En el post-mortem la CPU no pasó de 46 %, y eso muestra que **la infraestructura no es el indicador primario** |
| Memoria | < 80 % | 80 – 90 % | > 90 % | El docente advierte OOM con t3.small |
| Disco `/` | < 70 % | 70 – 85 % | > 85 % | Más `predict_linear` a 4 h |
| CPU steal (créditos t3) | < 5 % | 5 – 10 % | > 10 % | Agotamiento de créditos burstable |
| Pérdida al ritmo actual (CLP/hora) | 0 | 0 – 279.720 | ≥ 279.720 | Rojo desde el valor de **1 agendamiento por hora** (post-mortem 4.2) |

Presupuesto de error: con un SLO de agenda del 99 %, el presupuesto es el 1 % de los agendamientos. El *burn rate* sale de `(1 - éxito) / 0,01`. En el incidente el éxito fue 0 %, lo que da un burn rate de 100x: el presupuesto mensual se agota en unas 3 horas del horario comercial, igual que lo que reporta el post-mortem en §4.4.

---

## 4. Consultas PromQL y recording rules

Filtro común para RED: `F = route!~"/metrics|/health|/admin/fallas"` (H2).

### 4.1 Recording rules (`monitoring/prometheus/rules/andys-recording.yml`)

Por qué usar recording rules:
1. `histogram_quantile` sobre todos los buckets es costoso y se reevalúa en cada refresco de cada panel. Precalcularlo cada 10 s baja la carga en la t3.medium.
2. Un mismo nombre (`servicio:http_latencia_p95:1m`) se reutiliza en los 3 dashboards, en las reglas de alerta y en `medir_mttd.py`, así que la lógica es la misma en todos lados (ind. 4: "sin repetir lógica").
3. Los parámetros económicos quedan versionados en un solo lugar.

Nombres según la convención `nivel:métrica:operación`.

```yaml
groups:
- name: andys-parametros            # post-mortem 4.2; cambiar aquí si Finanzas actualiza valores
  interval: 1m
  rules:
  - { record: negocio:valor_agendamiento_clp,  expr: vector(279720) }   # 1.332.000 x 0,21
  - { record: negocio:valor_oportunidad_clp,   expr: vector(186480) }   # 1.332.000 x 0,14
  - { record: negocio:valor_reserva_clp,       expr: vector(1132200) }  # 1.332.000 x 0,85
  - { record: negocio:tasa_rechazo_normal,     expr: vector(0.04) }
  - { record: negocio:prob_abandono_pago,      expr: vector(0.22) }     # post-mortem 4.3
  - { record: finops:tipo_cambio_clp_usd,      expr: vector(950) }
- name: andys-red
  interval: 10s
  rules:
  - record: servicio:http_requests:rate1m
    expr: sum by (servicio) (rate(http_requests_total{route!~"/metrics|/health|/admin/fallas"}[1m]))
  - record: servicio:http_disponibilidad:ratio_rate5m
    # "or ... * 0" evita que una plataforma sin 5xx desaparezca de la división
    expr: |
      1 - (
        ( sum by (servicio) (rate(http_requests_total{route!~"/metrics|/health|/admin/fallas",status_code=~"5.."}[5m]))
          or sum by (servicio) (rate(http_requests_total{route!~"/metrics|/health|/admin/fallas"}[5m])) * 0 )
        / sum by (servicio) (rate(http_requests_total{route!~"/metrics|/health|/admin/fallas"}[5m])) )
  - record: servicio:http_latencia_p95:1m
    expr: histogram_quantile(0.95, sum by (le, servicio) (rate(http_request_duration_seconds_bucket{route!~"/metrics|/health|/admin/fallas"}[1m])))
  - record: servicio:http_latencia_p95:5m
    expr: histogram_quantile(0.95, sum by (le, servicio) (rate(http_request_duration_seconds_bucket{route!~"/metrics|/health|/admin/fallas"}[5m])))
  - record: servicio:http_bajo_2_5s:ratio_rate5m     # SLI complementario exacto (H3)
    expr: |
      sum by (servicio) (rate(http_request_duration_seconds_bucket{le="2.5",route!~"/metrics|/health|/admin/fallas"}[5m]))
      / sum by (servicio) (rate(http_request_duration_seconds_count{route!~"/metrics|/health|/admin/fallas"}[5m]))
  - record: destino:dependencia_latencia_p95:1m
    expr: histogram_quantile(0.95, sum by (le, servicio, destino) (rate(dependencia_request_duration_seconds_bucket[1m])))
- name: andys-negocio
  interval: 10s
  rules:
  - record: negocio:agenda_exito:ratio_rate1m
    expr: sum(rate(agendamientos_confirmados_total[1m])) / sum(rate(agendamientos_solicitados_total[1m]))
  - record: negocio:agenda_exito:ratio_rate5m
    expr: sum(rate(agendamientos_confirmados_total[5m])) / sum(rate(agendamientos_solicitados_total[5m]))
  - record: sucursal:agenda_exito:ratio_rate5m
    expr: |
      (sum by (sucursal) (rate(agendamientos_confirmados_total[5m])) or sum by (sucursal) (rate(agendamientos_solicitados_total[5m])) * 0)
      / sum by (sucursal) (rate(agendamientos_solicitados_total[5m]))
  - record: negocio:crm_vinculacion:ratio_rate5m
    expr: sum(rate(oportunidades_vinculadas_total[5m])) / sum(rate(oportunidades_creadas_total[5m]))
  - record: negocio:pagos_fallidos:ratio_rate5m
    expr: sum(rate(pagos_total{resultado=~"rechazado|error"}[5m])) / sum(rate(pagos_total[5m]))
- name: andys-perdidas              # CLP por segundo; los paneles multiplican por 60 o 3600
  interval: 10s
  rules:
  - record: perdida:agenda_clp:rate5m
    expr: clamp_min(sum(rate(agendamientos_solicitados_total[5m])) - sum(rate(agendamientos_confirmados_total[5m])), 0) * scalar(negocio:valor_agendamiento_clp)
  - record: perdida:crm_clp:rate5m
    expr: clamp_min(sum(rate(oportunidades_creadas_total[5m])) - sum(rate(oportunidades_vinculadas_total[5m])), 0) * scalar(negocio:valor_oportunidad_clp)
  - record: perdida:pagos_clp:rate5m
    expr: |
      clamp_min(sum(rate(pagos_total{resultado=~"rechazado|error"}[5m])) - scalar(negocio:tasa_rechazo_normal) * sum(rate(pagos_total[5m])), 0)
      * scalar(negocio:prob_abandono_pago) * scalar(negocio:valor_reserva_clp)
- name: andys-finops                # costo mensual proyectado (§7.3), en USD
  interval: 5m
  rules:
  - { record: finops:costo_mensual_usd, expr: vector(30.51), labels: { componente: "EC2 t3.medium" } }
  - { record: finops:costo_mensual_usd, expr: vector(1.60),  labels: { componente: "EBS gp3 20 GiB" } }
  - { record: finops:costo_mensual_usd, expr: vector(6.54),  labels: { componente: "CloudWatch Logs" } }
  - { record: finops:costo_mensual_usd, expr: vector(3.70),  labels: { componente: "Metricas y alarmas" } }
  - { record: finops:costo_mensual_usd, expr: vector(3.15),  labels: { componente: "Dashboard y Logs Insights" } }
  - { record: finops:costo_mensual_usd, expr: vector(0),     labels: { componente: "SNS y software OSS" } }
```

### 4.2 Catálogo de consultas

**Infraestructura, orientadas a aislar fallas.** La pauta pide al menos 3; las Q1–Q8 se presentan con captura.

| # | Propósito | PromQL | Unidad | Escenario que revela |
|---|---|---|---|---|
| Q1 | CPU de la EC2 desglosada (user, system, iowait, steal) | `100 * sum by (mode) (rate(node_cpu_seconds_total{mode!="idle"}[1m])) / scalar(count(count by (cpu) (node_cpu_seconds_total)))` | % | Descarta la saturación como causa ("la CPU no era el problema"). El steal indica falta de créditos t3 |
| Q2 | Memoria usada | `100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)` | % | OOM por exceso de contenedores |
| Q3 | Disco `/` usado y horas para llenarse | `100 * (1 - node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs\|overlay"} / node_filesystem_size_bytes{mountpoint="/",fstype!~"tmpfs\|overlay"})` y `predict_linear(node_filesystem_avail_bytes{mountpoint="/",fstype!~"tmpfs\|overlay"}[30m], 4*3600) < 0` | %, bool | Logs o TSDB que llenan el disco |
| Q4 | p95 por plataforma | `servicio:http_latencia_p95:1m` (la regla usa `histogram_quantile(0.95, sum by (le, servicio)(rate(..._bucket{F}[1m])))`) | s | `db_lenta`, `gateway_lento` |
| Q5 | Tasa de 5xx por plataforma | `1 - servicio:http_disponibilidad:ratio_rate5m` | % | Errores del proveedor, caídas |
| Q6 | Aislar la dependencia lenta | `topk(3, destino:dependencia_latencia_p95:1m)` | s | `gateway_lento`: `servicio="pagos", destino="gateway-externo"` sube a 3–8 s **sin que cambie la CPU** |
| Q7 | Degradación transversal de BD (H6, H7) | `count(servicio:http_latencia_p95:1m{servicio=~"stock\|agenda\|crm\|pagos"} > 0.5) >= 3` | n.º de plataformas | `db_lenta`: 3 o más plataformas con BD se degradan a la vez y web/gateway no. Umbral de 0,5 s = 50 % de la meta EP1 (**SUPUESTO**, validar contra la línea base) |
| Q8 | Vista del balanceador | `sum by (proxy) (rate(haproxy_backend_http_responses_total{code="5xx"}[1m]))` y `haproxy_backend_active_servers{proxy=~"bk_.*"} == 0` | req/s, bool | Muestra que HAProxy "ve verde" mientras el negocio falla (post-mortem §5). VERIFICAR los nombres de label con `curl -s localhost:8404/metrics \| grep backend_http_responses` |
| Q9 | Saturación de cada proceso Node | `nodejs_eventloop_lag_p99_seconds` y `process_resident_memory_bytes` por `servicio` | s, bytes | Un proceso bloqueado frente a una dependencia lenta |
| Q10 | Targets caídos | `up == 0` y `count(up == 0) or vector(0)` | bool | Ceguera de la recolección |

**Negocio:**

| # | Propósito | PromQL | Unidad |
|---|---|---|---|
| Q11 | Éxito de la agenda (global y por sucursal) | `negocio:agenda_exito:ratio_rate1m` y `sucursal:agenda_exito:ratio_rate5m{sucursal=~"$sucursal"}` | percentunit |
| Q12 | Oportunidades huérfanas por minuto | `60 * (sum(rate(oportunidades_creadas_total[1m])) - sum(rate(oportunidades_vinculadas_total[1m])))` | oportunidades/min |
| Q13 | Tasa de pagos fallidos y lo que respondió el proveedor | `negocio:pagos_fallidos:ratio_rate5m` y `sum by (resultado) (rate(autorizaciones_total[1m]))` | %, req/s |
| Q13b | "Lo que el sitio cree" frente a lo que guarda la BD | `60*sum(rate(visitas_agendadas_sitio_total{resultado="ok"}[1m]))` contra `60*sum(rate(agendamientos_confirmados_total[1m]))` | visitas/min |

**Valorización en CLP.** Ventanas: `$__range`, el rango visible en Grafana (se fija al intervalo de la simulación), para lo acumulado, y `[5m]` para el ritmo actual.

| # | Propósito | PromQL |
|---|---|---|
| Q14 | Pérdida bruta por agenda en la ventana | `clamp_min(sum(increase(agendamientos_solicitados_total[$__range])) - sum(increase(agendamientos_confirmados_total[$__range])), 0) * scalar(negocio:valor_agendamiento_clp)` |
| Q15 | Pérdida por CRM en la ventana | `clamp_min(sum(increase(oportunidades_creadas_total[$__range])) - sum(increase(oportunidades_vinculadas_total[$__range])), 0) * scalar(negocio:valor_oportunidad_clp)` |
| Q16 | Pérdida por pagos en la ventana (fórmula exacta del post-mortem 4.3) | `clamp_min(sum(increase(pagos_total{resultado=~"rechazado\|error"}[$__range])) - 0.04 * sum(increase(pagos_total[$__range])), 0) * 0.22 * 1132200` |
| Q17 | Pérdida total al ritmo actual (CLP/hora) | `3600 * sum({__name__=~"perdida:(agenda\|crm\|pagos)_clp:rate5m"})` |
| Q18 | Pérdida neta (factores de recontacto del post-mortem 4.3) | `0.5597 * Q14 + 0.40 * Q15 + Q16`. Agenda: 272/486 = 0,5597 no recuperado. CRM: 40 % sin recontacto (65/163) |

Comprobación de la fórmula de pagos con el post-mortem 4.3: (229 − round(0,04 × 412 = 16,48) = 16) = 213 en exceso; 213 × 0,22 = 46,86, redondeado a 47; 47 × 1.132.200 = **CLP 53.213.400**. Q16 no redondea, así que da un valor continuo (≈ 212,52 × 0,22 × 1.132.200). Esto se explica en el README.

---

## 5. Pipeline de CloudWatch

### 5.1 Agente (`cloudwatch/amazon-cloudwatch-agent.json`)

Se reutiliza el de la EP3 con cuatro cambios:
1. Retención de **30 días**, alineada con la ventana mensual del presupuesto de error y con el diseño B de la EP4.
2. Filtro `exclude` para no ingerir las líneas del scrape `/metrics`, que son ruido y costo. Las de `/health` se conservan porque sirven de *heartbeat*.
3. Se elimina la sección `prometheus` con EMF. La EP4 la marcaba como costo y ahora la cubre Prometheus.
4. Se conservan `mem_used_percent` y `disk used_percent`.

```json
{
  "agent": { "metrics_collection_interval": 60, "run_as_user": "root", "omit_hostname": true },
  "metrics": {
    "namespace": "CWAgent",
    "append_dimensions": { "InstanceId": "${aws:InstanceId}" },
    "metrics_collected": {
      "mem":  { "measurement": ["mem_used_percent"] },
      "disk": { "measurement": ["used_percent"], "resources": ["/"], "drop_device": true }
    }
  },
  "logs": {
    "force_flush_interval": 5,
    "logs_collected": { "files": { "collect_list": [
      { "file_path": "/var/log/andysmotors/agenda.log",
        "log_group_name": "/andysmotors/plataformas",
        "log_stream_name": "agenda",
        "retention_in_days": 30,
        "filters": [ { "type": "exclude", "expression": "\"ruta\":\"/metrics\"" } ] }
      /* misma entrada para web, stock, crm, pagos y gateway */
    ] } }
  }
}
```

VERIFICAR la sintaxis de `filters` en la versión del agente instalada. Crear el log group **antes** con CLI y tags (§5.5): si lo crea el agente, nace sin etiquetas.

### 5.2 Filtros métricos (namespace `AndysMotors`, log group `/andysmotors/plataformas`)

Ningún filtro usa `"escenario de falla modificado"`, que es una señal de administración del laboratorio.

| filterName / metricName | filterPattern exacto | value | default | unit | Uso |
|---|---|---|---|---|---|
| `AgendamientosDescartados` | `{ $.mensaje = "agendamiento descartado sin persistir" }` | `1` | `0` | Count | **Alarma principal AC-5** |
| `OportunidadesSinCliente` | `{ $.mensaje = "oportunidad creada sin cliente asociado" }` | `1` | `0` | Count | Alarma CRM |
| `PagosTotales` | `{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" && $.metodo = "POST" }` | `1` | `0` | Count | Denominador de la tasa |
| `PagosFallidos` | `{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" && ($.status = 402 \|\| $.status >= 500) }` | `1` | `0` | Count | Numerador de la tasa |
| `PagosLentos` | `{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" && $.duracion_ms > 3000 }` | `1` | `0` | Count | SLA de latencia de 3 s |
| `ErroresAplicacion` | `{ $.nivel = "error" }` | `1` | `0` | Count | Panel del dashboard (sin alarma) |
| `LatenciaPagosMs` | `{ $.servicio = "pagos" && $.mensaje = "peticion atendida" && $.ruta = "/api/pagos" }` | `$.duracion_ms` | (sin default) | Milliseconds | Panel con p95 |
| `HeartbeatLogs` | `{ $.mensaje = "peticion atendida" && $.ruta = "/health" }` | `1` | (sin default) | Count | Alarma de pipeline o instancia caída |

Son 8 métricas de filtro más 2 de CWAgent: **10 métricas personalizadas**.

El conteo por sucursal no se resuelve con una dimensión del filtro. Agregarla haría que la alarma sin dimensión no exista y multiplicaría las series por 5. Se resuelve con Logs Insights.

**Los filtros solo cuentan eventos posteriores a su creación**: se crean antes de lanzar la simulación.

### 5.3 SNS

- Tópico `andysmotors-alertas` (el mismo nombre de la EP4), con tags.
- Suscripción `email` a la casilla de soporte. **Confirmar antes de simular**: la suscripción debe aparecer en estado `Confirmed`. Esa captura va a `evidencias/`.

### 5.4 Alarmas

| Alarma | Métrica | Stat | Period | Eval / DatapointsToAlarm | Umbral | TreatMissingData | Justificación |
|---|---|---|---|---|---|---|---|
| **AndysMotors-Agenda-Silenciosa** (AC-5) | `AgendamientosDescartados` | Sum | 60 | 1 / 1 | `>= 1` | notBreaching | El evento no existe en operación normal: cada uno es un cliente con una reserva falsa (CLP 279.720 esperados). Con ~25 agendamientos por minuto, el SLA del 98 % se rompe con el primer minuto. Period 60 en vez de los 300 de la EP3 para bajar el MTTD |
| AndysMotors-CRM-Oportunidades-Huerfanas | `OportunidadesSinCliente` | Sum | 60 | 1 / 1 | `>= 1` | notBreaching | En operación normal la web siempre envía `cliente_id` |
| AndysMotors-Pagos-Fallidos | Metric math `100 * m1 / m2` (m1 = `PagosFallidos`, m2 = `PagosTotales`) | Sum | 60 | 3 / 3 | `> 10` | notBreaching | Lo normal es ≈ 5 %. Con ~25 pagos por minuto, 1 de 1 sería ruidoso: P(≥10 % en un minuto) ≈ 13 %, y en 3 minutos seguidos ≈ 0,2 % |
| AndysMotors-Pagos-Lentos | `PagosLentos` | Sum | 60 | 2 / 2 | `>= 3` | notBreaching | Pagos sobre el SLA de 3 s. Lo normal es < 0,5 s |
| AndysMotors-Pipeline-Logs | `HeartbeatLogs` | Sum | 300 | 1 / 1 | `< 1` | **breaching** | HAProxy chequea `/health` cada 5 s. Si no llegan líneas, se cayó el agente o la instancia (SPOF). Es la alarma que protege a las demás |
| AndysMotors-FinOps-Ingesta-Logs (IL 4.3) | `AWS/Logs IncomingBytes`, `LogGroupName=/andysmotors/plataformas` | Sum | 3600 | 1 / 1 | `> 26640000` | notBreaching | Presupuesto de 12,96 GB/mes ≈ 17,76 MB/h × 1,5 de margen (método de la EP4 §7.2). Puede dispararse bajo carga simulada; si ocurre, sirve como evidencia del control de costo |
| (Opcional) AndysMotors-Negocio-Critico | Alarma compuesta `ALARM(Agenda) OR ALARM(CRM) OR ALARM(Pagos-Fallidos)` | — | — | — | — | — | Un solo correo por incidente para reducir ruido. USD 0,50/mes, **PENDIENTE DE VERIFICAR** |

Todas las alarmas llevan `AlarmActions` y `OKActions` hacia el tópico SNS. La `AlarmDescription` incluye el runbook y el valor en CLP por evento.

### 5.5 Comandos AWS CLI

Se ejecutan en la EC2 (credenciales de `LabInstanceProfile`) o en la terminal del Learner Lab. No llevan credenciales en el código. `ACCOUNT_ID` e `INSTANCE_ID` se obtienen en tiempo de ejecución.

```bash
export AWS_REGION=us-east-1
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
TOKEN=$(curl -sX PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 300")
INSTANCE_ID=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/instance-id)
LG=/andysmotors/plataformas
TAGS_KV='Proyecto=AndysMotors-Observabilidad,Entorno=Laboratorio,Responsable=<nombre.apellido>,CentroDeCostos=CC-TI-100,Plataforma=observabilidad,AccionCorrectiva=AC-4'

# 1. Log group con tags y retención (antes de iniciar el agente)
aws logs create-log-group --log-group-name "$LG" --tags "$TAGS_KV"
aws logs put-retention-policy --log-group-name "$LG" --retention-in-days 30

# 2. Agente (paquete del SO y luego carga de la config del repo)
sudo dnf install -y amazon-cloudwatch-agent
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl -a fetch-config -m ec2 \
  -c file:$HOME/andysmotors-eft/cloudwatch/amazon-cloudwatch-agent.json -s

# 3. Filtros métricos (uno por fila de §5.2; ejemplo con el principal)
aws logs put-metric-filter --log-group-name "$LG" \
  --filter-name AgendamientosDescartados \
  --filter-pattern '{ $.mensaje = "agendamiento descartado sin persistir" }' \
  --metric-transformations metricName=AgendamientosDescartados,metricNamespace=AndysMotors,metricValue=1,defaultValue=0,unit=Count
# Probar el patrón con una línea real (sirve de evidencia de trazabilidad):
aws logs test-metric-filter --filter-pattern '{ $.mensaje = "agendamiento descartado sin persistir" }' \
  --log-event-messages "$(grep -m1 'descartado' /var/log/andysmotors/agenda.log)"

# 4. SNS
TOPIC_ARN=$(aws sns create-topic --name andysmotors-alertas \
  --tags Key=Proyecto,Value=AndysMotors-Observabilidad Key=Entorno,Value=Laboratorio \
         Key=Responsable,Value=<nombre.apellido> Key=CentroDeCostos,Value=CC-TI-100 \
         Key=Plataforma,Value=observabilidad Key=AccionCorrectiva,Value=AC-5 \
  --query TopicArn --output text)
aws sns subscribe --topic-arn "$TOPIC_ARN" --protocol email --notification-endpoint <correo-soporte>
aws sns list-subscriptions-by-topic --topic-arn "$TOPIC_ARN"   # esperar estado confirmado, no PendingConfirmation

# 5. Alarma principal AC-5
aws cloudwatch put-metric-alarm --alarm-name AndysMotors-Agenda-Silenciosa \
  --alarm-description "Agenda responde 201 sin guardar. Cada evento ~ CLP 279.720. Runbook: dashboard AndysMotors-EFT-Unificado" \
  --namespace AndysMotors --metric-name AgendamientosDescartados --statistic Sum \
  --period 60 --evaluation-periods 1 --datapoints-to-alarm 1 --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold --treat-missing-data notBreaching \
  --alarm-actions "$TOPIC_ARN" --ok-actions "$TOPIC_ARN" \
  --tags Key=Proyecto,Value=AndysMotors-Observabilidad Key=Entorno,Value=Laboratorio \
         Key=Responsable,Value=<nombre.apellido> Key=CentroDeCostos,Value=CC-TI-100 \
         Key=Plataforma,Value=agenda Key=AccionCorrectiva,Value=AC-5
# Alarma con metric math (Pagos-Fallidos): usar --metrics file://cloudwatch/alarmas/pagos-fallidos.json

# 6. Dashboard unificado y sus tags (PutDashboard no acepta tags, H13)
envsubst < cloudwatch/dashboard-unificado.json > /tmp/dash.json
aws cloudwatch put-dashboard --dashboard-name AndysMotors-EFT-Unificado --dashboard-body file:///tmp/dash.json
aws cloudwatch tag-resource --resource-arn "arn:aws:cloudwatch::${ACCOUNT_ID}:dashboard/AndysMotors-EFT-Unificado" \
  --tags Key=Proyecto,Value=AndysMotors-Observabilidad Key=CentroDeCostos,Value=CC-TI-100

# 7. Evidencia posterior a la simulación
aws cloudwatch describe-alarm-history --alarm-name AndysMotors-Agenda-Silenciosa \
  --history-item-type StateUpdate --start-date <inicio_utc> --end-date <fin_utc> > evidencias/alarm_history.json
```

### 5.6 Dashboard unificado de CloudWatch: `AndysMotors-EFT-Unificado`

Construido a partir del procesamiento de logs (ind. 6). Las consultas de Logs Insights excluyen siempre `ruta in ["/health","/metrics"]` y `mensaje = "escenario de falla modificado"`.

| # | Widget | Tipo | Fuente / consulta |
|---|---|---|---|
| 1 | Runbook y semáforo SLO/SLA | text | Markdown con la tabla de §3 y los pasos de respuesta |
| 2 | Estado de las alarmas | alarm | Las 6 alarmas de §5.4 |
| 3 | Eventos de negocio en el rango | metric, singleValue | `AgendamientosDescartados`, `OportunidadesSinCliente`, `PagosFallidos`, `PagosLentos`, `ErroresAplicacion` (Sum, `setPeriodToTimeRange`) |
| 4 | Agendamientos descartados por minuto | metric, timeSeries | Sum, period 60, anotación horizontal en 1 (umbral de alarma) |
| 5 | Tasa de pagos fallidos (%) | metric math | `100*m1/m2`, anotaciones en 6 % y 10 % |
| 6 | Pérdida estimada (CLP) | metric math | `m_agenda*279720 + m_crm*186480` (Sum por período). Muestra la trazabilidad log → métrica → pesos |
| 7 | p95 por plataforma (ms) | log, timeSeries | `filter mensaje="peticion atendida" and ruta not in ["/health","/metrics"] \| stats pct(duracion_ms,95) as p95_ms by bin(1m), servicio` |
| 8 | Respuestas 5xx por plataforma | log, timeSeries | `filter mensaje="peticion atendida" and status>=500 \| stats count(*) as e5xx by bin(1m), servicio` |
| 9 | Agendamientos perdidos por sucursal | log, bar | `filter mensaje="agendamiento descartado sin persistir" \| stats count(*) as perdidos by sucursal \| sort perdidos desc` |
| 10 | Eventos críticos | log, table | `filter nivel in ["warn","error"] and mensaje != "escenario de falla modificado" \| stats count(*) as eventos, min(@timestamp) as primero, max(@timestamp) as ultimo, latest(request_id) as ejemplo by servicio, nivel, mensaje \| sort eventos desc` |
| 11 | Contraste "CPU verde, negocio rojo" | metric, eje doble | `AWS/EC2 CPUUtilization` y `CWAgent mem_used_percent` frente a `AgendamientosDescartados` |
| 12 | Costo de la API de métricas (método EP4) | metric math | `AWS/Usage CallCount` (Service=CloudWatch, Resource=PutMetricData) → `(m/1000)*0.01` |

**Plan de capturas para la trazabilidad (ind. 14, 18 %).** Se sigue un mismo `request_id` de punta a punta:
1. `tail` de `agenda.log` con la línea JSON.
2. El log stream `agenda` en CloudWatch Logs, con esa línea.
3. Resultado de `test-metric-filter`.
4. Gráfico de la métrica `AndysMotors/AgendamientosDescartados`.
5. La alarma en `ALARM`, con su historial.
6. El correo de SNS, con la hora.
7. La fila de la bitácora con el `ON` de `agenda_silenciosa`.

---

## 6. Especificación de los 3 dashboards de Grafana

Reglas comunes:
- Refresco de 5 s y rango fijo al intervalo de la simulación, tomado de la bitácora.
- Variables `$plataforma` = `label_values(http_requests_total, servicio)` (multi, con All) y `$sucursal` = `label_values(agendamientos_solicitados_total, sucursal)`, con *value mappings* para las tildes.
- Umbrales en modo absoluto, con *thresholds style* "line + area" en las series de tiempo. Cada panel lleva una descripción breve.

### 6.1 Infraestructura (lenguaje técnico) — `01-infraestructura.json`

| # | Título | Tipo | Consulta | Unidad / ejes | Umbrales |
|---|---|---|---|---|---|
| 1 | Targets de scrape activos | stat | `count(up == 1)` / `count(up)` | número | Rojo si es menor que el total (9) |
| 2 | CPU de la EC2 por modo (%) | time series apilada | Q1 | eje Y "% CPU", 0–100 | 70 / 85 |
| 3 | Memoria usada (%) | gauge | Q2 | percent 0–100 | 80 / 90 |
| 4 | Disco raíz usado (%) | bar gauge | Q3 | percent | 70 / 85 |
| 5 | Latencia p95 por plataforma (s) | time series | `servicio:http_latencia_p95:1m{servicio=~"$plataforma"}` | eje Y "segundos (p95)", unidad s | 1 / 2 / 3 (verde, amarillo, naranja, rojo) |
| 6 | Disponibilidad no-5xx por plataforma (%) | time series | `servicio:http_disponibilidad:ratio_rate5m{servicio=~"$plataforma"}` | percentunit, min 0,95 | 0,999 / 0,995 / 0,99 |
| 7 | p95 de dependencias externas e internas (s) | time series | Q6 | s | 1 / 2 |
| 8 | Plataformas con BD degradada | stat | `count(servicio:http_latencia_p95:1m{servicio=~"stock\|agenda\|crm\|pagos"} > 0.5) or vector(0)` | número (0–4) | 2 amarillo / 3 rojo |
| 9 | Estado RED por plataforma | table | `servicio:http_requests:rate1m`, `1-servicio:http_disponibilidad:ratio_rate5m`, `servicio:http_latencia_p95:5m` (merge por `servicio`) | req/s, %, s | Color de fondo por celda según §3 |
| 10 | Backends HAProxy | state timeline | `haproxy_backend_active_servers{proxy=~"bk_.*"}` | 0 = DOWN | 0 rojo, ≥1 verde |

Tipos usados: stat, time series, gauge, bar gauge, table y state timeline.

### 6.2 Negocio (lenguaje ejecutivo) — `02-negocio.json`

| # | Título | Tipo | Consulta | Unidad | Umbrales |
|---|---|---|---|---|---|
| 1 | ¿Se guardan las visitas que agendan los clientes? (%) | stat grande | `negocio:agenda_exito:ratio_rate1m` | percentunit | 0,995 / 0,99 / 0,98 |
| 2 | Visitas pedidas, "confirmadas" por el sitio y guardadas, por minuto | time series | `60*sum(rate(agendamientos_solicitados_total[1m]))`, Q13b, `60*sum(rate(agendamientos_confirmados_total[1m]))` | visitas/min | — (la brecha entre líneas es el mensaje) |
| 3 | Visitas no guardadas por sucursal | bar chart | `clamp_min(sum by (sucursal)(increase(agendamientos_solicitados_total{sucursal=~"$sucursal"}[$__range])) - sum by (sucursal)(increase(agendamientos_confirmados_total{sucursal=~"$sucursal"}[$__range])),0)` | visitas | > 0 rojo |
| 4 | Oportunidades con cliente asignado (%) | gauge | `negocio:crm_vinculacion:ratio_rate5m` | percentunit | 0,995 / 0,98 |
| 5 | Pagos por resultado | pie (donut) | `sum by (resultado)(increase(pagos_total[$__range]))` | pagos | Colores fijos: aprobado verde, rechazado naranja, error rojo |
| 6 | Pagos fallidos (%) | stat | `negocio:pagos_fallidos:ratio_rate5m` | percent | 0,06 / 0,10 |
| 7 | Monto cobrado en la ventana (CLP) | stat | `sum(increase(monto_transado_clp_total[$__range]))` | moneda CLP (unidad custom "CLP ") | — |
| 8 | Pagos aprobados y fallidos por minuto | time series | `60*sum by (resultado)(rate(pagos_total[1m]))` | pagos/min | — |

Tipos usados: stat, time series, bar chart, gauge y pie.

### 6.3 Costos y Pérdidas (lenguaje gerencial) — `03-costos-perdidas.json`

| # | Título | Tipo | Consulta | Unidad | Umbrales |
|---|---|---|---|---|---|
| 1 | Pérdida estimada en la ventana (CLP) | stat grande | Q14 + Q15 + Q16 | CLP | > 0 rojo |
| 2 | Pérdida al ritmo actual (CLP por hora) | stat | Q17 | CLP/h | 0 verde, > 0 amarillo, ≥ 279.720 rojo |
| 3 | Pérdida por causa | bar gauge horizontal | Q14, Q15, Q16 con leyendas "Visitas falsas", "Clientes sin vendedor", "Reservas sin pagar" | CLP | — |
| 4 | Pérdida por minuto (CLP/min, apilada) | time series apilada (más la transformación *cumulative* para mostrar lo acumulado) | `60*perdida:agenda_clp:rate5m`, `60*perdida:crm_clp:rate5m`, `60*perdida:pagos_clp:rate5m` | CLP/min | — |
| 5 | Pérdida neta estimada tras recontacto (CLP) | stat | Q18 | CLP | — |
| 6 | Costo mensual de la observabilidad | table | `finops:costo_mensual_usd` (por `componente`) y columna CLP `* scalar(finops:tipo_cambio_clp_usd)` | USD / CLP | — |
| 7 | Costo de observabilidad por hora frente a pérdida por hora | bar chart | `sum(finops:costo_mensual_usd)*950/730` frente a Q17 | CLP/h (escala log) | — |
| 8 | Minutos de incidente que pagan un año de observabilidad | stat | `sum(finops:costo_mensual_usd)*12*950 / (154843440/278)` | min | < 15 verde |

Tipos usados: stat, bar gauge, time series, table y bar chart. El costo de AWS medido con `AWS/Usage` va en el dashboard de CloudWatch (widget 12). El datasource CloudWatch en Grafana es opcional (ver riesgo R8).

---

## 7. FinOps

### 7.1 Taxonomía (EP4 más dos mejoras)

| Clave | Valores | Convención | Cambio respecto de la EP4 |
|---|---|---|---|
| `Proyecto` | `AndysMotors-Observabilidad` | `Empresa-Iniciativa` | Igual |
| `Entorno` | `Laboratorio`, `Desarrollo`, `Produccion` | Lista cerrada, sin tildes | Igual |
| `Responsable` | `nombre.apellido` | Minúsculas | Igual (mismo valor de la EP4) |
| `CentroDeCostos` | `CC-TI-100` | `CC-ÁREA-NNN` | Igual |
| `Plataforma` | `web`, `stock`, `agenda`, `crm`, `pagos`, `gateway`, `multiple`, `observabilidad` | Minúsculas | **Se agrega `gateway`** |
| `AccionCorrectiva` | `AC-1` … `AC-7` | `AC-N` | **Nueva**: liga cada gasto a la acción del post-mortem que lo justifica |
| `Name` | Nombre legible | `andys-<rol>` | Solo en EC2, EBS y SG |

Recursos a etiquetar con `scripts/03_etiquetar.sh`, que llama a la API de cada servicio. Tag Editor falló en la EP4 por permisos.

| Recurso | Comando | Plataforma / AC |
|---|---|---|
| EC2 | `ec2 create-tags` | `multiple` / AC-1 |
| Volumen EBS raíz | `ec2 create-tags` | `multiple` / AC-1. Es un recurso secundario: la rúbrica penaliza omitirlo |
| Security Group | `ec2 create-tags` | `multiple` / AC-1 |
| Log group | `logs create-log-group --tags` o `logs tag-resource` | `observabilidad` / AC-4 |
| Tópico SNS | `sns create-topic --tags` o `sns tag-resource` | `observabilidad` / AC-5 |
| Cada alarma | `--tags` en `put-metric-alarm` | La plataforma que vigila / AC-5 o AC-7 |
| Dashboard | `cloudwatch tag-resource` (ARN sin región) | `observabilidad` / AC-4 |

No etiquetables: filtros métricos y métricas personalizadas. Se atribuyen por el log group y por la regla de reparto de la EP4 §8.2.

Auditoría: `scripts/04_auditar_tags.sh` usa `resourcegroupstaggingapi get-resources` con el mismo método de la EP4 y deja un CSV en `evidencias/`. La SCP de la EP4 se cita como control preventivo; no se puede probar en el Learner Lab.

### 7.2 Precios verificados (us-east-1, consultados el 2026-12-02)

| Ítem | Precio | Estado | Fuente |
|---|---|---|---|
| EC2 t3.medium Linux On-Demand | USD 0,0418/h | Verificado en la tabla oficial de T3. Fuentes de terceros indican 0,0416; se usa 0,0418 por ser la oficial y la más conservadora | aws.amazon.com/ec2/instance-types/t3/ |
| EBS gp3 | USD 0,08/GB-mes (incluye 3.000 IOPS y 125 MB/s) | Verificado de forma indirecta (doc oficial de AWS EMR y ejemplo de la página de precios EBS) | aws.amazon.com/ebs/pricing/ ; docs.aws.amazon.com/emr/…/emr-plan-storage-compare-volume-types.html |
| CloudWatch: métricas personalizadas | USD 0,30 por métrica al mes (primeras 10.000) | Verificado | aws.amazon.com/cloudwatch/pricing/ |
| CloudWatch Logs: ingesta Standard / Infrequent Access | USD 0,50 / 0,25 por GB | Verificado | ídem |
| CloudWatch Logs: almacenamiento | USD 0,03 por GB-mes | Verificado | ídem |
| Alarma estándar / de alta resolución | USD 0,10 / 0,30 por métrica de alarma al mes | Verificado | ídem |
| Capa gratuita de CloudWatch | 10 métricas, 10 alarmas, 5 GB de logs, 3 dashboards, 1 M de solicitudes de API | Verificado | ídem |
| Dashboard | USD 3,00 al mes por encima de los 3 gratuitos | **PENDIENTE DE VERIFICAR** en la página oficial (fuentes secundarias y EP4) | ídem |
| Logs Insights | USD 0,005 por GB escaneado | **PENDIENTE DE VERIFICAR** (fuentes secundarias) | ídem |
| SNS | USD 0,50 por millón de solicitudes (1 M gratis); email USD 2,00 por 100.000 (1.000 gratis) | Verificado de forma parcial (FAQ oficial; la página de precios no cargó la tabla) | aws.amazon.com/sns/faqs/ |

### 7.3 Costo mensual de la solución (24x7, 730 h, sin capa gratuita, criterio conservador de la EP4)

| Componente | Cantidad | USD/mes |
|---|---|---|
| EC2 t3.medium | 730 h × 0,0418 | 30,51 |
| EBS gp3 | 20 GiB × 0,08 | 1,60 |
| Ingesta de logs | 12,96 GB (18 MB/h medidos en la EP3 bajo carga; cota superior) | 6,48 |
| Almacenamiento de logs (30 días, ~15 % comprimido ≈ 1,94 GB, **SUPUESTO** EP4) | 1,94 GB × 0,03 | 0,06 |
| Métricas personalizadas | 10 × 0,30 | 3,00 |
| Alarmas | 7 métricas de alarma × 0,10 (la de metric math cuenta 2) | 0,70 |
| Dashboard de CloudWatch | 1 × 3,00 | 3,00 |
| Logs Insights (**SUPUESTO**: 30 GB escaneados al mes por refrescos) | 30 × 0,005 | 0,15 |
| SNS (< 1.000 correos, < 1 M solicitudes) | — | 0,00 |
| Prometheus, Grafana y node_exporter (OSS) | — | 0,00 |
| **Total** | | **USD 45,50/mes ≈ CLP 43.225** |
| **Anual** | | **USD 546,00 ≈ CLP 518.700** |

- Con capa gratuita, el costo baja a unos USD 36,15/mes: solo se pagan 7,96 GB de ingesta y no se pagan métricas, alarmas ni dashboard. En una cuenta del Learner Lab la capa gratuita puede no aplicar; se informa como cota inferior.
- Costo por hora: ≈ **CLP 59/h**.
- Escenario a escala de producción: el diseño B de la EP4 (30 instancias) costaba USD 635,70/mes = USD 7.628,40/año ≈ **CLP 7.246.980/año**.

### 7.4 Proyección financiera y ROI

Supuestos explícitos:

| Supuesto | Valor | Base |
|---|---|---|
| S1. Impacto proporcional a la duración | 154.843.440 / 278 min = **CLP 556.991 por minuto** | Post-mortem 4.3 y MTTR. **SUPUESTO**: reparto uniforme |
| S2. Duración nueva | MTTD ≤ 10 min (**SUPUESTO**, se valida con la simulación) + MTTA 15 min + mitigación 75 min = **100 min** | Post-mortem: MTTA 15 min; "las cinco mitigaciones se aplicaron en 75 minutos" |
| S3. Reducción de impacto (base) | 1 − 100/278 = **64,03 %** | S1 y S2 |
| S4. Frecuencia | 1 incidente de Nivel 1 al año (**SUPUESTO**; el caso no informa frecuencia) | Sensibilidad 0,5 a 2 |
| S5. Implementación | 40 h × CLP 25.000 = **CLP 1.000.000** por única vez (**SUPUESTO**; valor hora de la sala de crisis del post-mortem) | Post-mortem 4.3 |

Resultados:
- Pérdida evitada en el escenario base: 154.843.440 × 178/278 = **CLP 99.144.361 por incidente**.
- **Escenario base** (costo de laboratorio): (99.144.361 − 1.518.700) / 1.518.700 ≈ **ROI 6.428 %**.
- **Escenario conservador**: solo ventas perdidas (141.418.440), reducción del 50 %, costo de producción EP4-B más implementación. Beneficio 70.709.220 contra costo 8.246.980: **ROI ≈ 757 %**.
- **Punto de equilibrio**: un año de observabilidad equivale a 518.700 / 556.991 = **0,93 min** de incidente en el laboratorio, o a **13,0 min** a escala de producción. Este es el argumento central para la gerencia.

Sensibilidad (beneficio anual en CLP, impacto total):

| Frecuencia \ Reducción | 50 % | 64 % (base) | 80 % (MTTD 5 min, rollback 40 min) |
|---|---|---|---|
| 0,5 al año | 38.710.860 | 49.572.180 | 61.937.376 |
| 1 al año | 77.421.720 | 99.144.361 | 123.874.752 |
| 2 al año | 154.843.440 | 198.288.722 | 247.749.504 |

Incluso en el peor caso de la tabla (0,5 al año y 50 %), el beneficio es unas 4,7 veces el costo anual a escala de producción. El daño reputacional (38 reseñas de 1 estrella) no se valoriza.

---

## 8. Plan de simulación y medición del MTTD

**Antes de simular (lista bloqueante):**
- Targets 9/9 `UP`.
- Filtros métricos creados.
- Suscripción SNS confirmada.
- Alarmas en `OK` o `INSUFFICIENT_DATA`.
- Grafana con refresco de 5 s.
- OBS grabando las 3 pestañas o la pantalla completa.
- `date -u` anotado.
- Sesión del Learner Lab recién iniciada (más de 2 h restantes).

**Ejecución:**
1. Prueba en seco con `--velocidad 12` (~31 min) para validar paneles y alarmas.
2. Corrida final con la velocidad por defecto, **x6 (~62 min)**:
   ```bash
   tmux new -s inc
   export ANDYS_ADMIN_TOKEN=andys-lab   # el mismo valor del .env
   python3 scripts/simular_incidente.py --salida ~/andysmotors-eft/evidencias/bitacora/
   ```

**Momentos a grabar (minuto real con x6):**

| Minuto real | Evento | Dashboard que debe cambiar | Señal esperada |
|---|---|---|---|
| 12 | `agenda_silenciosa` ON | Negocio y Costos; CloudWatch | Éxito de la agenda a 0 %, alarma Agenda-Silenciosa |
| 21 | `db_lenta` ON | Infraestructura (Q7, p95 cerca de 1 s en amarillo) | 3 plataformas degradadas |
| 27 | `gateway_lento` ON | Infraestructura (Q6), Negocio (menos pagos por minuto) | p95 del gateway de 3 a 8 s, alarma Pagos-Lentos |
| 32 | `crm_huerfano` ON | Negocio (gauge del CRM), Costos | Alarma CRM |
| 35 | `gateway_rechazos` ON | Negocio (donut, tasa > 10 %) | Alarma Pagos-Fallidos |
| 43 | Hito de detección del post-mortem | — | Comparar contra las alarmas ya disparadas |
| 48–58 | Apagado progresivo | Todos | Vuelta a verde y correos de OK |

**Medición (`scripts/medir_mttd.py`):**
- Entradas: el CSV de la bitácora, `alarm_history.json` y la URL de Prometheus.
- Para cada `escenario,ON` toma `hora_real_utc` (H10).
- En Prometheus consulta `/api/v1/query_range` (step 5 s, desde ON hasta ON + 15 min) con la expresión de detección y busca el primer instante en que se cumple.
- En CloudWatch toma el primer `StateUpdate` a `ALARM` posterior a ON.
- La hora del correo SNS se toma de la cabecera del correo, en forma manual.

| Escenario | Expresión de detección en Prometheus | Alarma de CloudWatch |
|---|---|---|
| agenda_silenciosa | `negocio:agenda_exito:ratio_rate1m < 0.98` | Agenda-Silenciosa |
| db_lenta | `count(servicio:http_latencia_p95:1m{servicio=~"stock\|agenda\|crm\|pagos"} > 0.5) >= 3` | — (solo Prometheus, H6) |
| gateway_lento | `destino:dependencia_latencia_p95:1m{destino="gateway-externo"} > 2` | Pagos-Lentos |
| crm_huerfano | `negocio:crm_vinculacion:ratio_rate5m < 0.98` | CRM-Oportunidades-Huerfanas |
| gateway_rechazos | `negocio:pagos_fallidos:ratio_rate5m > 0.10` | Pagos-Fallidos |

Salida: `evidencias/mttd_resultados.csv` con las columnas `escenario, on_utc, deteccion_prom_utc, mttd_prom_s, alarma, alarma_utc, mttd_cw_s, correo_sns_utc, mttd_equivalente_incidente_min (= s × 6 / 60), mttd_postmortem_min (188), mejora_x`.

Lectura honesta para el README:
- La latencia del pipeline es tiempo real y no se acelera. El MTTD de la solución es `mttd_*_s`.
- La columna "equivalente" (× 6) es una cota pesimista. Por ejemplo, 2 min reales equivalen a 12 min del incidente, frente a 188 min: unas 15 veces menos.
- MTTD esperado (**SUPUESTO**): Prometheus entre 30 y 90 s (scrape de 10 s, regla de 10 s, ventana de 1 m). CloudWatch entre 1 y 3 min (flush de 5 s, filtro, period de 60 s y evaluación).

---

## 9. Riesgos, limitaciones y supuestos (ordenados por severidad)

| # | Severidad | Riesgo | Mitigación |
|---|---|---|---|
| R1 | Alta | La sesión del Learner Lab (unas 4 h) expira o se pierde SSH durante la corrida de 62 min | Sesión nueva, `tmux`/`nohup`, prueba en seco a x12. Con Ctrl+C el script apaga todas las fallas |
| R2 | Alta | Filtros métricos creados después del inicio o suscripción SNS sin confirmar: sin evidencia para los indicadores 7 y 14 | Lista bloqueante de §8 y captura del estado confirmado |
| R3 | Alta | Prometheus no resuelve los targets: la red no se llama `demo_andys`, o el gateway queda fuera (H12) | `docker network ls` y captura de Status > Targets 9/9 UP antes de simular |
| R4 | Alta | SPOF: una sola EC2 aloja la aplicación y el monitoreo; si cae, Prometheus y Grafana caen con ella | Alarma `Pipeline-Logs` con `breaching` en CloudWatch. Se declara como contingencia, no como HA |
| R5 | Media | La zona horaria de la bitácora es UTC en la EC2 y Chile en el PC de grabación | Medir con `hora_real_utc`; Grafana en UTC durante la grabación, o declarar la zona |
| R6 | Media | Disponibilidad base de Pagos ≈ 99,0 % por diseño (H4): el panel queda naranja aun sin falla | Explicarlo como hallazgo: el SLO de 99,5 % no es alcanzable sin reintentos frente al proveedor (sería un AC nuevo) |
| R7 | Media | El SLO de 2 s no detecta `db_lenta` (H6) | Alerta temprana en 1 s (EP1) y Q7 |
| R8 | Media | El datasource CloudWatch en Grafana (contenedor) no obtiene credenciales: IMDSv2 con hop limit 1 | El costo se muestra con reglas `finops:*` en Grafana y con `AWS/Usage` en CloudWatch. Opcional: `aws ec2 modify-instance-metadata-options --http-put-response-hop-limit 2` (VERIFICAR el permiso en LabRole) |
| R9 | Media | Falta de RAM en la t3.medium | `mem_limit` y `docker stats` como evidencia |
| R10 | Media | Billing, Cost Explorer, Budgets y Cost Allocation Tags limitados en el Learner Lab (EP4 §5.1) | Proyección con precios de lista y Pricing Calculator, y alarma FinOps de ingesta (IL 4.3) |
| R11 | Media | t3 en modo `unlimited`: sobrecargo por créditos excedidos | Panel de steal (Q1) y monitoreo de `CPUCreditBalance` |
| R12 | Baja | Buckets sin bordes en 2 s y 3 s (H3) | SLI `le="2.5"` complementario, explicado en el README |
| R13 | Baja | Montos de la simulación distintos de los del post-mortem (H11) | Simulación para la detección, post-mortem para el ROI |
| R14 | Baja | Tags no aplicables a filtros y métricas (H13) | Se documenta. Atribución por log group |
| R15 | Baja | La IP pública cambia al reiniciar | Las URLs de Grafana van en `.env`; no se escriben en el README |
| R16 | Baja | Recursos que quedan vivos al final | `99_limpiar.sh` y **terminar** la EC2 (el lab cuenta las instancias detenidas) |

**Supuestos y preguntas abiertas:**
- Que el Learner Lab permite t3.medium (la pauta lo pide; no se verificó la cuota).
- El volumen de logs de la EP3 (18 MB/h) se aplica a la EFT.
- La frecuencia de incidentes de Nivel 1.
- Las horas de implementación.
- Los 30 GB de Logs Insights al mes.
- Los precios de dashboards y Logs Insights, pendientes de confirmar en la página oficial.
- Los nombres de labels de HAProxy 3.0.
- El correo de soporte y el valor de `Responsable` los define el estudiante.

---

## Fuentes consultadas (2026-12-02)

- [Amazon CloudWatch pricing](https://aws.amazon.com/cloudwatch/pricing/)
- [Amazon EC2 T3 Instances (tabla de precios)](https://aws.amazon.com/ec2/instance-types/t3/)
- [DoiT, t3.medium us-east-1 (referencia secundaria)](https://www.doit.com/compute/spot/us-east-1/t3.medium)
- [Amazon EBS pricing](https://aws.amazon.com/ebs/pricing/)
- [AWS EMR, comparación gp2/gp3](https://docs.aws.amazon.com/us_en/emr/latest/ManagementGuide/emr-plan-storage-compare-volume-types.html)
- [Amazon SNS FAQs (precios de solicitudes y email)](https://aws.amazon.com/sns/faqs/)
- [Amazon SNS pricing](https://aws.amazon.com/sns/pricing/)
- [CloudWatch API TagResource (recursos etiquetables y ARN de dashboard)](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_TagResource.html)
- [Tagging your Amazon CloudWatch resources](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch-Tagging.html)
- [CloudWatch Omni pricing (referencia de Logs Insights)](https://aws.amazon.com/cloudwatch/omni/pricing/)
- [re:Post, Understanding CloudWatch Costs](https://www.repost.aws/articles/ARJhe7eJ4UQeC6vrhX33TtiQ/understanding-cloudwatch-costs-why-your-bill-jumped-what-s-driving-it-and-how-to-cut-it)

Archivos locales relevantes:
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\EFT\eft_ady1103_monitoreo_y_observabilidad.md`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\ADY1103-Activities\Casos\AndysMotors\eft\POST-MORTEM.md`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\ADY1103-Activities\Casos\AndysMotors\eft\README.md`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\ADY1103-Activities\Casos\AndysMotors\eft\scripts\simular_incidente.py`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\ADY1103-Activities\Casos\AndysMotors\demo\docker-compose.yml`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\ADY1103-Activities\Casos\AndysMotors\demo\app\src\lib\` (metrics.js, servidor.js, cliente.js, db.js, fallas.js, logger.js)
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\ADY1103-Activities\Casos\AndysMotors\demo\app\src\servicios\` (agenda.js, crm.js, pagos.js, gateway.js, web.js, stock.js)
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\EA3\Entrega\config\amazon-cloudwatch-agent.json`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\EA3\Resultados\resultados\filtros_metricos.json`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\EA3\Resultados\resultados\alarmas.json`
- `C:\Users\Marcelo\Documents\Duoc\Semestre-6\Monitoreo\EA4\Informe\Informe_EP4_borrador.md`
