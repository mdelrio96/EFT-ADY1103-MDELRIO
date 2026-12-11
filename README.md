# Observabilidad para Andys Motors: respuesta al incidente INC-2026-1114

Evaluación Final Transversal ADY1103 (Monitoreo y Observabilidad), Duoc UC. Repositorio: https://github.com/mdelrio96/EFT-ADY1103-MDELRIO

> **Declaración de uso de IA**
> 
> - **Herramienta:** Claude Code (Anthropic).
> - **Propósito de uso:** Apoyo en el diseño de la arquitectura de observabilidad para el incidente `INC-2026-1114`, generación de configuraciones (Prometheus, Grafana, CloudWatch, CloudFormation y GitHub Actions), creación de scripts de automatización y medición de MTTD, estimaciones FinOps y redacción de la documentación técnica.
> - **Prompt base utilizado:** *"Con base en el post-mortem del incidente INC-2026-1114 de Andys Motors (ADY1103), ayúdame a diseñar e implementar una solución de observabilidad en una instancia EC2 (t3.medium) en AWS Learner Lab que cubra las 7 acciones correctivas: configura Prometheus, Grafana y node_exporter con consultas PromQL, recording rules, alertas y tres dashboards (Infraestructura, Negocio y Costos/Pérdidas); arma el pipeline de CloudWatch Logs con filtros métricos, alarmas, dashboard unificado y notificaciones SNS; crea los scripts de despliegue, etiquetado FinOps, auditoría y medición de MTTD; y redacta la documentación técnica en el README.md dejando explícitos los supuestos y resultados medidos."*
> - **Responsabilidad:** El autor revisó, adaptó, ejecutó y validó la solución en el entorno de simulación, siendo responsable íntegro de la entrega y de las evidencias alojadas en `evidencias/`.

## Contenido

1. [Introducción](#1-introducción)
2. [Planteamiento del problema](#2-planteamiento-del-problema)
3. [Objetivos](#3-objetivos)
4. [Desarrollo de la solución](#4-desarrollo-de-la-solución)
5. [Conclusiones](#5-conclusiones)

---

## 1. Introducción

Andys Motors es una empresa chilena del rubro automotriz con sucursales en Santiago Centro, Providencia, Maipú, Concepción y Viña del Mar. Su operación comercial pasa por seis plataformas: web, stock, agenda de visitas, CRM, pagos y un gateway que conecta con un proveedor externo de medios de pago. Un cliente agenda una visita en el sitio, el CRM registra la oportunidad para el vendedor y la reserva se paga a través del proveedor.

El incidente INC-2026-1114, llamado "Sábado de agendas fantasma", fue de Nivel 1. La plataforma de agenda respondía 201 al cliente sin guardar la visita en la base de datos. Ningún indicador técnico se puso rojo: CPU, balanceador y disponibilidad HTTP seguían normales. El post-mortem del docente registra un MTTD de 188 minutos (3 h 08 min), un MTTR de 278 minutos y pérdidas por CLP 154.843.440, de las cuales CLP 141.418.440 corresponden a ventas perdidas. También quedaron 38 reseñas de una estrella, que no se valorizan.

Este repositorio contiene la respuesta de ingeniería a ese incidente: una sola instancia EC2 con el caso, un stack Prometheus y Grafana para el tiempo real, y un pipeline de CloudWatch (logs, filtros métricos, alarmas y SNS) que notifica a soporte. Se agregan tres dashboards (Infraestructura, Negocio y Costos y Pérdidas), una taxonomía de tags FinOps y una proyección de costo-beneficio.

## 2. Planteamiento del problema

### 2.1 Qué ocurrió

Durante el incidente, el simulador del docente activa cinco fallas combinadas: `agenda_silenciosa`, `db_lenta`, `gateway_lento`, `crm_huerfano` y `gateway_rechazos`. La más costosa es la primera. Mientras está activa, Agenda no consulta la base de datos y confirma visitas que no existen. Cada agendamiento perdido se valoriza en CLP 279.720 (CLP 1.332.000 por el 21 % definido en el post-mortem, §4.2); cada oportunidad de CRM sin cliente, en CLP 186.480; cada reserva de pago abandonada, en CLP 1.132.200. Las cifras de pagos, agendas y CRM son las del post-mortem y no se recalculan aquí. En pagos, por ejemplo, el exceso de fallos sobre el 4 % normal, con 22 % de abandono, da CLP 53.213.400.

La detección dependía de que alguien notara la anomalía: pasaron 188 minutos entre el inicio de la falla y su reconocimiento. Ese es el valor que la solución debe reducir.

### 2.2 SLA y SLO afectados

Los niveles de servicio corporativos del post-mortem (§2.3) y los objetivos internos de Andys Motors son estos:

| Indicador (horario 09:00-19:00) | SLO corporativo | SLA (rojo bajo este valor) | Objetivo interno | Afectado por el incidente |
|---|---|---|---|---|
| Disponibilidad no-5xx por plataforma | 99,5 % | 99,0 % | 99,9 % | Pagos, por los 502 del proveedor |
| Latencia p95 por plataforma | 2 s | 3 s | 1 s | stock, agenda, CRM y pagos (`db_lenta`); pagos (`gateway_lento`) |
| Éxito de agendamiento (confirmados sobre solicitados) | 99 % | 98 % | 99,5 % | Agenda: éxito de 0 % durante `agenda_silenciosa` |

Con un SLO de agenda del 99 %, el presupuesto de error es el 1 % de los agendamientos. Un éxito de 0 % da un burn rate de 100x, y el presupuesto mensual se agota en unas 3 horas del horario comercial.

### 2.3 Hallazgos que condicionan el diseño

El análisis del código del caso produjo hallazgos que cambian cómo se mide:

- `http_requests_total` cuenta también `/metrics` y `/health`. Todas las consultas RED excluyen esas rutas y `/admin/fallas`; sin el filtro, la disponibilidad sale inflada y la latencia, subestimada.
- El proveedor externo devuelve 1 % de errores 502 por diseño. La disponibilidad base de Pagos ronda el 99,0 %, es decir, está bajo el SLO de 99,5 % sin que haya incidente. Se documenta y no se oculta.
- `db_lenta` se inyecta en la aplicación, no en PostgreSQL, y deja el p95 cerca de 1 s, debajo del SLO de 2 s. Por eso se usa el objetivo interno de 1 s como alerta temprana y una regla que pide 3 de las 4 plataformas con base de datos degradadas a la vez.
- Los buckets del histograma de latencia no tienen borde en 2 s ni en 3 s. El p95 en esos valores se interpola, y se agrega un SLI complementario con `le="2.5"`.
- Un rechazo de pago responde 402, así que no afecta la disponibilidad 5xx. Se detecta con la métrica de negocio `pagos_total{resultado}`.

### 2.4 Umbrales de semáforo

Los dashboards usan cuatro niveles, derivados de los SLA y SLO:

| Indicador | Verde | Amarillo (alerta temprana) | Naranja (incumple SLO, cumple SLA) | Rojo (incumple SLA) |
|---|---|---|---|---|
| Disponibilidad no-5xx | ≥ 99,9 % | 99,5 a 99,9 % | 99,0 a 99,5 % | < 99,0 % |
| Latencia p95 | ≤ 1 s | 1 a 2 s | 2 a 3 s | > 3 s |
| Éxito de agenda | ≥ 99,5 % | 99 a 99,5 % | 98 a 99 % | < 98 % |

Los umbrales siguientes **no tienen objetivos internos ni cifras del post-mortem**. Son supuestos razonados y deben validarse contra la línea base de la simulación:

| Indicador | Verde | Amarillo | Rojo | Base del supuesto |
|---|---|---|---|---|
| Vinculación de oportunidades en CRM | ≥ 99,5 % | 98 a 99,5 % | < 98 % | Mismo criterio que la agenda |
| Pagos fallidos (rechazado más error) | ≤ 6 % | 6 a 10 % | > 10 % | 4 % de rechazos normales más cerca de 1 % de errores del proveedor |
| p95 de `gateway-externo` | ≤ 1 s | 1 a 2 s | > 2 s | Comportamiento normal de 80 a 400 ms |
| CPU de la EC2 | < 70 % | 70 a 85 % | > 85 % | Práctica habitual |
| Memoria | < 80 % | 80 a 90 % | > 90 % | Riesgo de OOM en la instancia |
| Disco `/` | < 70 % | 70 a 85 % | > 85 % | Práctica habitual, más `predict_linear` a 4 h |
| CPU steal | < 5 % | 5 a 10 % | > 10 % | Agotamiento de créditos de la familia t3 |
| Plataformas con BD degradada (p95 > 0,5 s) | 0 a 1 | 2 | ≥ 3 | 0,5 s equivale al 50 % de la meta de 1 s |

Los umbrales de las alarmas de CloudWatch (Sección 4.4) siguen la misma lógica: un evento de agenda descartada basta para alarmar, porque en operación normal no ocurre y cada uno es un cliente con una reserva falsa.

## 3. Objetivos

**Objetivo general.** Reducir el tiempo de detección de fallas silenciosas de negocio en Andys Motors, de los 188 minutos del INC-2026-1114 a un valor medido en minutos, combinando monitoreo de infraestructura, de aplicación y de costos en una sola arquitectura cuyo costo mensual quede por debajo de lo que pierde la empresa en pocos minutos de incidente.

**Objetivos específicos**, uno por acción correctiva (AC) del post-mortem:

| AC | Objetivo | Artefacto principal |
|---|---|---|
| AC-1 | Contar con un dashboard de Infraestructura que aísle fallas de CPU, memoria, disco, latencia y dependencias | `grafana/dashboards/01-infraestructura.json` |
| AC-2 | Mostrar al área de negocio, en lenguaje ejecutivo, si las visitas, oportunidades y pagos se están guardando | `grafana/dashboards/02-negocio.json` |
| AC-3 | Valorizar en CLP lo que se pierde por minuto y contrastarlo con el costo de observar | `grafana/dashboards/03-costos-perdidas.json` |
| AC-4 | Centralizar los logs de las seis plataformas en CloudWatch y unificarlos en un dashboard | `cloudwatch/dashboard-unificado.json` |
| AC-5 | Alarmar sobre una métrica personalizada de negocio y notificar a soporte por SNS | `scripts/02_configurar_cloudwatch.sh` |
| AC-6 | Etiquetar los recursos con una taxonomía que permita atribuir costos | `finops/taxonomia-tags.md` |
| AC-7 | Proyectar el costo de la observabilidad frente a las pérdidas del post-mortem | `finops/costo-observabilidad.csv`, `finops/proyeccion-roi.csv` |

## 4. Desarrollo de la solución

La sección responde, en orden, a lo que pide la pauta: tipos de monitoreo, métricas de infraestructura con PromQL, instrumentación y logs, alarmas y notificaciones, FinOps y evidencias dinámicas.

### 4.1 Arquitectura de la solución

La arquitectura es una EC2 `t3.medium` (Amazon Linux 2023, perfil `LabInstanceProfile`, 20 GiB gp3) que ejecuta tres grupos de componentes:

- El entorno del caso: seis plataformas Node.js, PostgreSQL y HAProxy, en ocho contenedores.
- El stack de monitoreo: Prometheus, Grafana y node_exporter.
- El CloudWatch Agent, instalado en el host, que envía los logs a servicios administrados de AWS (CloudWatch Logs, filtros métricos, alarmas, dashboards y SNS).

Los dos planos se complementan. Prometheus y Grafana dan la vista en tiempo real de infraestructura, RED (tasa, errores, duración) y negocio. CloudWatch sigue funcionando si la instancia cae y sostiene la alarma de negocio con notificación por correo.

Esto responde a la integración de los tres tipos de monitoreo que pide la pauta:

| Tipo de monitoreo | Herramienta | Qué detecta en este caso |
|---|---|---|
| Infraestructura | node_exporter, Prometheus, Grafana (dashboard 01) | CPU, memoria, disco, backends de HAProxy, latencia por plataforma |
| Aplicación y negocio | métricas propias de las plataformas, logs en CloudWatch, filtros métricos, dashboard 02 | Agendas no guardadas, CRM sin cliente, pagos fallidos |
| Costos | recording rules `finops:*` y `perdida:*`, dashboard 03, `AWS/Usage` en CloudWatch | CLP perdidos por minuto frente al costo mensual de observar |

La correlación entre ellos es el argumento de fondo del incidente: la infraestructura se veía sana (en el post-mortem la CPU no superó el 46 %) mientras el negocio perdía agendas. Solo los indicadores de negocio y de logs revelan la falla, y el dashboard de costos traduce esa falla a pesos.

**Decisión de red.** Prometheus se une a la red Docker del caso (`demo_andys`, declarada como externa) y a una red propia `monitoreo`, y resuelve los targets por DNS de Docker (por ejemplo `agenda-api:8083`). Se descartaron `network_mode: host`, que pierde aislamiento y publica el 9090 en todas las interfaces, y la IP privada de la instancia, que cambia en cada despliegue. El nombre de la red `demo_andys` se comprobó con `docker network ls`, y con ella Prometheus resuelve los 10 targets en `UP`. node_exporter corre en la red del host para medir la red real de la máquina, y Prometheus lo alcanza con `host.docker.internal:9100`.

**Esta arquitectura es de contingencia, no de alta disponibilidad.** La EC2 es un punto único de falla (ver Sección 4.10).

### 4.2 Flujo de trazabilidad de la métrica personalizada



El flujo sigue un mismo `request_id` de punta a punta, en siete pasos:

1. La plataforma Agenda escribe una línea JSON en `/var/log/andysmotors/agenda.log` con el mensaje `agendamiento descartado sin persistir`.
2. El CloudWatch Agent la envía al log group `/andysmotors/plataformas`, stream `agenda`.
3. El filtro métrico `AgendamientosDescartados` la reconoce, y `aws logs test-metric-filter` permite probar el patrón con una línea real.
4. La línea se transforma en un punto de la métrica `AndysMotors/AgendamientosDescartados`.
5. La alarma `AndysMotors-Agenda-Silenciosa` pasa a `ALARM` cuando la suma por minuto es mayor o igual a 1.
6. SNS envía el correo a soporte.
7. La hora del correo se compara con la hora `ON` de `agenda_silenciosa` en la bitácora, y esa diferencia es el MTTD.

> ![Paso 1: línea JSON en el log local de Agenda](evidencias/capturas/c08-trazab-1-log-local.png)
>
> *Figura 1. Paso 1 de la trazabilidad: línea JSON `agendamiento descartado sin persistir` en el log local de Agenda, con su `request_id`.*

> ![Paso 2: la misma línea en CloudWatch Logs, consultada con filter-log-events](evidencias/capturas/c09-trazab-2-log-stream.png)
>
> *Figura 2. Paso 2: la misma línea buscada en CloudWatch Logs (`/andysmotors/plataformas`, stream `agenda`) con el mismo `request_id`.*
>
> La búsqueda en `/andysmotors/plataformas`, stream `agenda`, se hizo por terminal con `aws logs filter-log-events` y el mismo `request_id`.

> ![Paso 3: test-metric-filter reconoce la línea](evidencias/capturas/c10-trazab-3-test-metric-filter.png)
>
> *Figura 3. Paso 3: `test-metric-filter` confirma que el patrón del filtro reconoce la línea.*

> ![Paso 4: métrica AgendamientosDescartados en CloudWatch](evidencias/capturas/c11-trazab-4-metrica.png)
>
> *Figura 4. Paso 4: métrica `AgendamientosDescartados` en CloudWatch.*

> ![Paso 5: alarma AndysMotors-Agenda-Silenciosa en ALARM](evidencias/capturas/c12-trazab-5-alarma-alarm.png)
>
> *Figura 5. Paso 5: alarma `AndysMotors-Agenda-Silenciosa` en estado `ALARM` (vista general de alarmas).*
>
> La captura muestra la vista general de alarmas de CloudWatch. El historial completo de cambios de estado está en [`evidencias/alarm_history.json`](evidencias/alarm_history.json).

> ![Paso 6: correo de SNS con la alarma ALARM](evidencias/capturas/c13-trazab-6-correo-sns.png)
>
> *Figura 6. Paso 6: correo de SNS con el cambio `OK -> ALARM`, recibido a las 22:31 (01:31:00 UTC).*

> ![Paso 7: fila ON de agenda_silenciosa en la bitácora](evidencias/capturas/c14-trazab-7-bitacora.png)
>
> *Figura 7. Paso 7: fila `ON` de `agenda_silenciosa` en la bitácora, con `hora_real_utc`.*

### 4.3 Stack Prometheus y Grafana

Archivos, todos comentados línea por línea (la pauta pide archivos de configuración sustentados):

| Archivo | Función |
|---|---|
| [`monitoring/docker-compose.yml`](monitoring/docker-compose.yml) | Define Prometheus, Grafana y node_exporter, con límites de memoria y la red externa del caso |
| [`monitoring/.env.example`](monitoring/.env.example) | Plantilla de variables; la contraseña real de Grafana va en `monitoring/.env`, que no se versiona |
| [`monitoring/prometheus/prometheus.yml`](monitoring/prometheus/prometheus.yml) | Scrape targets, intervalos y retención |
| [`monitoring/prometheus/rules/andys-recording.yml`](monitoring/prometheus/rules/andys-recording.yml) | Recording rules RED, negocio, pérdidas, parámetros económicos y FinOps |
| [`monitoring/prometheus/rules/andys-alertas.yml`](monitoring/prometheus/rules/andys-alertas.yml) | Una regla de alerta por escenario del simulador |
| [`grafana/provisioning/datasources/prometheus.yml`](grafana/provisioning/datasources/prometheus.yml) | Fuente de datos de Grafana hacia Prometheus |
| [`grafana/provisioning/dashboards/dashboards.yml`](grafana/provisioning/dashboards/dashboards.yml) | Carga automática de los tres dashboards |

Targets: las seis plataformas (`web-api:8081`, `stock-api:8082`, `agenda-api:8083`, `crm-api:8084`, `pagos-api:8085`, `gateway-externo:8086`), HAProxy en `haproxy:8404`, node_exporter, Grafana (`grafana:3000`) y el propio Prometheus. El diseño espera 10 targets activos, en 5 jobs. El intervalo de scrape es de 10 s, lo que da al menos 6 muestras en una ventana `rate(...[1m])`, y la retención es de 15 días o 2 GB (rotación de datos).

Se usan recording rules para precalcular `histogram_quantile`, que es costoso en una `t3.medium` si se reevalúa en cada refresco de cada panel, y para que una misma definición (por ejemplo `servicio:http_latencia_p95:1m`) sirva a los tres dashboards, a las alertas y a `medir_mttd.py`.

**Consultas PromQL orientadas a aislar fallas de infraestructura.** La pauta exige al menos tres con evidencia visual; el diseño define diez (Q1 a Q10) y se presentan con captura las cuatro siguientes. Todas las consultas RED excluyen `route=~"/metrics|/health|/admin/fallas"`.

| Consulta | PromQL | Qué descarta o revela |
|---|---|---|
| Q1, CPU por modo | `100 * sum by (mode) (rate(node_cpu_seconds_total{mode!="idle"}[1m])) / scalar(count(count by (cpu) (node_cpu_seconds_total)))` | Descarta la saturación como causa; el modo `steal` indica falta de créditos t3 |
| Q4, p95 por plataforma | `servicio:http_latencia_p95:1m` | `db_lenta` y `gateway_lento` |
| Q6, dependencia lenta | `topk(3, destino:dependencia_latencia_p95:1m)` | `gateway_lento`: la dependencia de pagos hacia el proveedor sube a 3-8 s sin que cambie la CPU |
| Q7, BD transversal | `count(servicio:http_latencia_p95:1m{servicio=~"stock\|agenda\|crm\|pagos"} > 0.5) >= 3` | `db_lenta`: tres o más plataformas con base de datos se degradan a la vez |

> ![10 de 10 targets en UP](evidencias/capturas/c01-targets-up.png)
>
> *Figura 8. Los 10 targets de Prometheus en estado `up` antes de simular.*

> ![Q1: CPU de la EC2 por modo](evidencias/capturas/c02-promql-cpu.png)
>
> *Figura 9. Consulta Q1: uso de CPU de la EC2 por modo.*
>
> ![Q4: latencia p95 por servicio](evidencias/capturas/c03-promql-p95.png)
>
> *Figura 10. Consulta Q4: latencia p95 por servicio (`servicio:http_latencia_p95:1m`).*
>
> ![Q6: dependencias más lentas](evidencias/capturas/c04-promql-dependencia.png)
>
> *Figura 11. Consulta Q6: las tres dependencias con mayor latencia p95 (`topk(3, destino:dependencia_latencia_p95:1m)`).*
>
> ![Q7: base de datos degradada de forma transversal](evidencias/capturas/c05-promql-bd-transversal.png)
>
> *Figura 12. Consulta Q7: base de datos degradada de forma transversal; el valor 3 indica tres servicios sobre 0,5 s.*

> ![docker stats con el consumo de memoria de los contenedores](evidencias/capturas/c06-docker-stats.png)
>
> *Figura 13. `docker stats --no-stream`: consumo de CPU y memoria de los contenedores.*

### 4.4 Pipeline de CloudWatch y alarmas

Archivos: [`cloudwatch/amazon-cloudwatch-agent.json`](cloudwatch/amazon-cloudwatch-agent.json), con su explicación clave por clave en [`cloudwatch/amazon-cloudwatch-agent.md`](cloudwatch/amazon-cloudwatch-agent.md) (el formato JSON no admite comentarios), y [`cloudwatch/dashboard-unificado.json`](cloudwatch/dashboard-unificado.json). El script [`scripts/02_configurar_cloudwatch.sh`](scripts/02_configurar_cloudwatch.sh) crea el log group, los filtros, el tópico SNS, las alarmas y el dashboard con AWS CLI, sin credenciales en el código: toma las del rol de la instancia.

El agente envía seis logs a un solo log group, con retención de 30 días, y descarta antes de enviarlas las líneas del scrape `/metrics` para no pagar su ingesta. Las de `/health` se conservan, porque alimentan la alarma de heartbeat.

Los filtros métricos viven en el namespace `AndysMotors`. Los filtros solo cuentan eventos posteriores a su creación, así que se crean antes de simular. Los principales:

| Métrica | Condición del log | Uso |
|---|---|---|
| `AgendamientosDescartados` | mensaje `agendamiento descartado sin persistir` | Alarma principal (AC-5) |
| `OportunidadesSinCliente` | mensaje `oportunidad creada sin cliente asociado` | Alarma de CRM |
| `PagosTotales` y `PagosFallidos` | peticiones a `/api/pagos`; fallidas con status 402 o 5xx | Tasa de pagos fallidos |
| `PagosLentos` | `duracion_ms > 3000` en pagos | SLA de latencia de 3 s |
| `HeartbeatLogs` | peticiones a `/health` | Alarma de pipeline caído |

Alarmas definidas en el script, con la justificación del umbral:

| Alarma | Condición | Justificación |
|---|---|---|
| `AndysMotors-Agenda-Silenciosa` | Suma de `AgendamientosDescartados` ≥ 1 en 60 s | No existe en operación normal; cada evento es una reserva falsa de CLP 279.720. El periodo de 60 s, en lugar de 300 s, reduce el MTTD |
| `AndysMotors-CRM-Oportunidades-Huerfanas` | Suma ≥ 1 en 60 s | La web siempre envía `cliente_id` |
| `AndysMotors-Pagos-Fallidos` | `100 * PagosFallidos / PagosTotales` > 10, tres periodos seguidos | Lo normal es cerca de 5 %; exigir 3 de 3 evita falsos positivos con un volumen cercano a 25 pagos por minuto (SUPUESTO de volumen) |
| `AndysMotors-Pagos-Lentos` | Suma ≥ 3 en dos periodos seguidos | Pagos sobre el SLA de 3 s |
| `AndysMotors-Pipeline-Logs` | `HeartbeatLogs` < 1 en 300 s, con datos faltantes tratados como incumplimiento | Detecta caída del agente o de la instancia; protege a las demás alarmas |
| `AndysMotors-FinOps-Ingesta-Logs` | `IncomingBytes` > 26.640.000 por hora | Presupuesto de 12,96 GB al mes con un margen de 1,5 (IL 4.3) |

El volumen de agendamientos por minuto que sustenta estos umbrales (unos 25 antes de la campaña y unos 63 después) es un SUPUESTO de diseño. El tráfico real de la corrida quedó registrado en los `trafico_*.log` y en la bitácora de `evidencias/bitacora/`.

Todas las alarmas notifican al tópico SNS `andysmotors-alertas`. La suscripción de correo debe quedar en estado confirmado antes de simular.

Dashboard unificado `AndysMotors-EFT-Unificado`: según el diseño, doce widgets que combinan métricas de los filtros, consultas de Logs Insights (p95 por plataforma, 5xx, agendas perdidas por sucursal, eventos críticos) y un widget de contraste entre CPU y agenda descartada, que muestra "CPU verde, negocio rojo".

> ![Suscripción SNS confirmada](evidencias/capturas/c07-sns-confirmada.png)
>
> *Figura 14. Suscripción del tópico `andysmotors-alertas` en SNS, en estado confirmado.*

> ![Dashboard unificado AndysMotors-EFT-Unificado en CloudWatch](evidencias/capturas/c15-dashboard-cloudwatch.png)
>
> *Figura 15. Dashboard unificado `AndysMotors-EFT-Unificado` de CloudWatch con los datos de la simulación.*

> ![Alertas de Prometheus en estado firing](evidencias/capturas/c16-alertas-prometheus.png)
>
> *Figura 16. Prometheus, Alerts: `AgendaExitoBajoSLA` y `BaseDeDatosDegradadaTransversal` en `FIRING`; `ProveedorPagosLento` en `PENDING`.*

### 4.5 Dashboards de Grafana

Los tres dashboards se generan con [`scripts/generar_dashboards.py`](scripts/generar_dashboards.py) y se cargan por provisioning. Refrescan cada 5 s. Todos usan al menos tres tipos de visualización, títulos explícitos, ejes con unidad y umbrales por color tomados de la Sección 2.4.

| Dashboard | Archivo | Lenguaje | Paneles (según el diseño) | Tipos de visualización |
|---|---|---|---|---|
| Infraestructura | [`01-infraestructura.json`](grafana/dashboards/01-infraestructura.json) | Técnico | 10: targets activos, CPU por modo, memoria, disco, p95, disponibilidad, dependencias, BD degradada, tabla RED, backends HAProxy | stat, time series, gauge, bar gauge, table, state timeline |
| Negocio | [`02-negocio.json`](grafana/dashboards/02-negocio.json) | Ejecutivo | 8: éxito de agenda, visitas pedidas y guardadas por minuto, visitas no guardadas por sucursal, CRM, pagos por resultado y fallidos, monto cobrado | stat, time series, bar chart, gauge, pie |
| Costos y Pérdidas | [`03-costos-perdidas.json`](grafana/dashboards/03-costos-perdidas.json) | Gerencial | 8: pérdida en la ventana, pérdida por hora, pérdida por causa, pérdida por minuto, pérdida neta, costo mensual de observar, costo frente a pérdida por hora, minutos de incidente que pagan un año de observabilidad | stat, bar gauge, time series, table, bar chart |

Los valores de `sucursal` van sin tildes en la aplicación (`Maipu`, `Concepcion`, `Vina del Mar`); los dashboards las muestran con tilde mediante value mappings.

El valor en CLP de cada falla viene de las recording rules `perdida:agenda_clp:rate5m`, `perdida:crm_clp:rate5m` y `perdida:pagos_clp:rate5m`, que multiplican la diferencia entre eventos solicitados y completados por el valor unitario del post-mortem. El panel de pérdida neta aplica además los factores de recontacto del post-mortem (0,5597 para agenda y 0,40 para CRM).

Evidencias dinámicas. La pauta pide un GIF o video de cada dashboard reaccionando al incidente simulado:

>
> ![Dashboard de Infraestructura](evidencias/gifs/01-infraestructura.gif)
>
> *Figura 17. Dashboard de Infraestructura durante la simulación. El minuto y las fallas activas de cada fotograma están en `evidencias/gifs/tiempos-infra.txt`.*

>
> ![Dashboard de Negocio](evidencias/gifs/02-negocio.gif)
>
> *Figura 18. Dashboard de Negocio durante la simulación. El minuto y las fallas activas de cada fotograma están en `evidencias/gifs/tiempos-negocio.txt`.*

>
> ![Dashboard de Costos y Pérdidas](evidencias/gifs/03-costos-perdidas.gif)
>
> *Figura 19. Dashboard de Costos y Pérdidas durante la simulación. El minuto y las fallas activas de cada fotograma están en `evidencias/gifs/tiempos-costos.txt`.*


### 4.6 FinOps: tags y costo

**Tags.** La taxonomía completa está en [`finops/taxonomia-tags.md`](finops/taxonomia-tags.md). Incluye el valor `gateway` en `Plataforma` y la clave `AccionCorrectiva`, que liga cada gasto con la acción del post-mortem que lo justifica. Seis claves son obligatorias (`Proyecto`, `Entorno`, `Responsable`, `CentroDeCostos`, `Plataforma`, `AccionCorrectiva`) y `Name` se aplica solo a EC2, EBS y Security Group. Se etiquetan la EC2, su volumen raíz, el Security Group, el log group, el tópico SNS, cada alarma y el dashboard. Los filtros métricos y las métricas personalizadas no admiten tags, y su costo se atribuye por el log group.

[`scripts/03_etiquetar.sh`](scripts/03_etiquetar.sh) usa la API de cada servicio porque Tag Editor falla por permisos en el Learner Lab. [`scripts/04_auditar_tags.sh`](scripts/04_auditar_tags.sh) consulta `resourcegroupstaggingapi`, comprueba las seis claves y escribe `evidencias/auditoria_etiquetas.csv`. La auditoría detecta claves ausentes, no valores incorrectos. Activar las claves como tags de asignación de costos en Billing no es posible en el Learner Lab, porque el acceso a Billing está limitado.

> ![Salida de 04_auditar_tags.sh](evidencias/capturas/c17-auditoria-tags.png)
>
> *Figura 20. Salida de `04_auditar_tags.sh`: auditoría de etiquetas de los recursos.*
>
> Detalle por recurso en [`evidencias/auditoria_etiquetas.csv`](evidencias/auditoria_etiquetas.csv), con el ID de cuenta reemplazado por `<cuenta>`.

**Costo mensual proyectado.** Cálculo 24x7 (730 h), sin capa gratuita, a partir de precios de lista en us-east-1 consultados el 2026-12-02 (detalle en [`finops/costo-observabilidad.csv`](finops/costo-observabilidad.csv)):

| Componente | USD al mes | Estado del precio |
|---|---|---|
| EC2 t3.medium (730 h x 0,0418) | 30,51 | Verificado en la tabla oficial de T3 |
| EBS gp3, 20 GiB | 1,60 | Verificado de forma indirecta |
| Ingesta de logs, 12,96 GB | 6,48 | Verificado; volumen SUPUESTO (18 MB/h bajo carga, usados como cota) |
| Almacenamiento de logs, 1,94 GB | 0,06 | Verificado; volumen SUPUESTO |
| Métricas personalizadas, 10 | 3,00 | Verificado |
| Alarmas, 7 métricas de alarma | 0,70 | Verificado |
| Dashboard de CloudWatch, 1 | 3,00 | Verificado de forma indirecta el 2026-12-05: la página oficial confirma 3 dashboards gratuitos y el cobro por hora; el monto sale de fuentes secundarias |
| Logs Insights, 30 GB escaneados | 0,15 | Precio verificado el 2026-12-05 en la AWS Price List API (us-east-1); el volumen de 30 GB es un SUPUESTO |
| SNS, Prometheus, Grafana y node_exporter | 0,00 | Capa gratuita de SNS (verificación parcial) y software libre |
| **Total** | **45,50 (≈ CLP 43.225 al mes)** | Tipo de cambio de CLP 950 por USD, SUPUESTO |

El costo anual es de USD 546 (≈ CLP 518.700), unos CLP 59 por hora. Con capa gratuita bajaría a unos USD 36,15 al mes, pero en una cuenta de Learner Lab puede no aplicar, por lo que se informa como cota inferior. Como referencia de escala, una arquitectura de producción de 30 instancias costaría USD 635,70 al mes, unos CLP 7.246.980 al año.

> Costo real facturado: no disponible. El Learner Lab limita Billing y Cost Explorer (ver 4.10), así que la tabla anterior es un cálculo con los precios de la fecha de la sesión y no un gasto medido.

**Proyección costo-beneficio.** Supuestos, todos con base en el post-mortem salvo los marcados:

| Supuesto | Valor | Base |
|---|---|---|
| S1. Impacto por minuto | CLP 556.991 (154.843.440 dividido en 278 min) | Post-mortem; SUPUESTO de reparto uniforme en el tiempo |
| S2. Duración con la solución | 100 min = MTTD ≤ 10 + MTTA 15 + mitigación 75 | MTTA y mitigación del post-mortem; el MTTD de 10 min es un SUPUESTO que valida la simulación |
| S3. Reducción de impacto | 64,03 % (1 − 100/278) | Derivado de S1 y S2 |
| S4. Frecuencia | 1 incidente de Nivel 1 al año | SUPUESTO; el caso no informa frecuencia |
| S5. Implementación | 40 h x CLP 25.000 = CLP 1.000.000 | SUPUESTO con el valor hora de la sala de crisis del post-mortem |

Con esos supuestos, la pérdida evitada en el escenario base es de CLP 99.144.361 por incidente. Frente a un costo anual de CLP 1.518.700 (observabilidad más implementación), el ROI base es de 6.428 %. El escenario conservador considera solo ventas perdidas, una reducción del 50 % y el costo de esa arquitectura de producción más implementación: beneficio de CLP 70.709.220 contra CLP 8.246.980, ROI de 757 %. Un año de observabilidad de laboratorio equivale a 0,93 minutos de incidente, y a escala de producción, a 13,0 minutos. El resto de los escenarios está en [`finops/proyeccion-roi.csv`](finops/proyeccion-roi.csv).

Estos son resultados de un modelo con supuestos, no de una medición. La corrida real (sección 4.7) respalda el supuesto S2: la detección de `agenda_silenciosa` en Prometheus tomó 45 s, equivalentes a 9,0 minutos del incidente, dentro del límite de 10 minutos.

### 4.7 Simulación y medición del MTTD

El docente provee el script `simular_incidente.py` (repositorio `ADY1103-Activities`, carpeta del caso Andys Motors; no se copia aquí). Corre a velocidad x6 por defecto: unos 62 minutos reales representan el incidente completo. Antes de la corrida final se hace una prueba en seco a velocidad x12 (unos 31 minutos). El orden de eventos esperado, en minutos reales con x6:

| Minuto | Evento | Dashboard o alarma que debe reaccionar |
|---|---|---|
| 12 | `agenda_silenciosa` ON | Negocio y Costos; alarma `Agenda-Silenciosa` |
| 21 | `db_lenta` ON | Infraestructura (Q7, p95 cerca de 1 s en amarillo) |
| 27 | `gateway_lento` ON | Infraestructura (Q6); alarma `Pagos-Lentos` |
| 32 | `crm_huerfano` ON | Negocio (CRM); alarma `CRM-Oportunidades-Huerfanas` |
| 35 | `gateway_rechazos` ON | Negocio (pagos fallidos); alarma `Pagos-Fallidos` |
| 48 a 58 | Apagado progresivo | Retorno a verde y correos de OK |

[`scripts/medir_mttd.py`](scripts/medir_mttd.py) toma la hora UTC de cada `ON` en la bitácora, busca en Prometheus el primer instante en que se cumple la expresión de detección (sumando el `for:` de la alerta) y toma la primera transición a `ALARM` en el historial de CloudWatch. La bitácora se compara en UTC porque Amazon Linux 2023 usa UTC y el script del docente escribe también la hora local de la máquina. Escribe `evidencias/mttd_resultados.csv`.

**Valor esperado según el diseño (SUPUESTO, no medido).** Prometheus entre 30 y 90 s; CloudWatch entre 1 y 3 minutos. La latencia del pipeline es tiempo real y la aceleración x6 no la afecta, de modo que el MTTD de la solución es el valor en segundos. Para compararlo con el incidente se multiplica por 6, lo que da una cota pesimista: 30 a 90 s equivalen a 3 a 9 minutos del incidente, y 1 a 3 minutos a 6 a 18 minutos, contra 188 minutos. `db_lenta` solo se detecta con Prometheus, porque no tiene alarma en CloudWatch.

Los montos perdidos en la simulación no se comparan con los del post-mortem: con el volumen estimado, `agenda_silenciosa` dejaría unos 2.800 agendamientos simulados sin guardar, frente a los 486 del incidente real (SUPUESTO de volumen). La simulación demuestra la detección, y el post-mortem sostiene la proyección financiera.

> Bitácora de la corrida final (a x12): [`evidencias/bitacora/bitacora_incidente_20261211-012402.csv`](evidencias/bitacora/bitacora_incidente_20261211-012402.csv). Trazas de tráfico: [`trafico_base_20261211-012402.log`](evidencias/bitacora/trafico_base_20261211-012402.log) y [`trafico_campana_20261211-012402.log`](evidencias/bitacora/trafico_campana_20261211-012402.log).

> Historial de alarmas exportado (33 transiciones de CloudWatch): [`evidencias/alarm_history.json`](evidencias/alarm_history.json).

**Resultado medido** (corrida final a x12, bitácora `20261211-012402`, datos en [`evidencias/mttd_resultados.csv`](evidencias/mttd_resultados.csv)). Los minutos equivalentes multiplican los segundos por 12 y dividen entre 60, para expresarlos en tiempo del incidente.

| Escenario | ON (UTC) | Detección Prometheus | Alarma CloudWatch | Minutos equivalentes (Prometheus) | Mejora frente al post-mortem |
|---|---|---|---|---|---|
| `agenda_silenciosa` | 01:30:02 | 45 s | 59 s | 9,0 | 20,9 veces (188 min) |
| `db_lenta` | 01:34:27 | 80 s | sin alarma (solo Prometheus) | 16,0 | 11,8 veces |
| `gateway_lento` | 01:37:22 | 55 s | 130 s | 11,0 | 17,1 veces |
| `crm_huerfano` | 01:39:52 | 55 s | 67 s | 11,0 | 17,1 veces |
| `gateway_rechazos` | 01:41:32 | 125 s | 184 s | 25,0 | 7,5 veces |

La hora del correo SNS no quedó registrada en el CSV (`correo_sns_utc` vacío); la captura `c13` muestra la alarma recibida a las 22:31 (hora local) y el correo está en el historial de alarmas.

### 4.8 Estructura del repositorio

```
.
├── README.md
├── .github/workflows/                      validar.yml (CI en cada push) y desplegar.yml (despliegue manual)
├── infra/                                  ec2-monitoreo.yaml, plantilla CloudFormation de la EC2
├── monitoring/                             docker-compose, .env.example, prometheus.yml y reglas
├── grafana/                                provisioning y los tres dashboards
├── cloudwatch/                             agente (json y explicación) y dashboard unificado
├── finops/                                 taxonomía de tags y dos CSV de costos y ROI
├── scripts/                                01 a 04, 99, generar_dashboards.py y medir_mttd.py
└── evidencias/                             bitacora/, capturas/ y gifs/ de la corrida final
```

### 4.9 Cómo reproducir

La vía recomendada es la pipeline de GitHub Actions. [`validar.yml`](.github/workflows/validar.yml) revisa la configuración en cada push sin tocar AWS. [`desplegar.yml`](.github/workflows/desplegar.yml) se ejecuta a mano y tiene dos opciones. `desplegar` crea la pila [`infra/ec2-monitoreo.yaml`](infra/ec2-monitoreo.yaml) y ejecuta los scripts 01 a 04 dentro de la EC2 por SSM. `destruir` limpia y borra la pila. Como el Learner Lab no permite crear roles IAM, la pipeline usa las credenciales temporales del laboratorio como secretos y hay que renovarlas en cada sesión. 

La ejecución manual, sin pipeline, queda como respaldo. Requisitos: una EC2 `t3.medium` con Amazon Linux 2023, Docker y Compose, el rol `LabInstanceProfile`, y el repositorio del caso clonado (variable `CASO_DIR`). La región se define en `${AWS_REGION}`; los precios de FinOps corresponden a `us-east-1`. Los scripts no contienen credenciales.

```bash
# 0. Región y contraseña de Grafana (el archivo .env real no se versiona)
export AWS_REGION=<región del Learner Lab>
cp monitoring/.env.example monitoring/.env     # editar GF_ADMIN_PASSWORD

# 1. Caso Andys Motors más Prometheus, Grafana y node_exporter
CASO_DIR=<ruta al clon del caso>/demo bash scripts/01_levantar_stack.sh

# 2. Pipeline de CloudWatch (hacerlo ANTES de simular)
CORREO_ALERTAS=<correo-soporte> RESPONSABLE=<nombre.apellido> bash scripts/02_configurar_cloudwatch.sh

# 3 y 4. Etiquetado FinOps y auditoría
RESPONSABLE=<nombre.apellido> bash scripts/03_etiquetar.sh
bash scripts/04_auditar_tags.sh

# 5. Simulación (script del docente), en tmux por si se corta la sesión
tmux new -s inc
export ANDYS_ADMIN_TOKEN=<valor definido en el .env del caso>
python3 <ruta al repo docente>/eft/scripts/simular_incidente.py --salida evidencias/bitacora/

# 6. Medición del MTTD
# Sin --alarm-name: exporta el historial de todas las alarmas, incluidas las cuatro que usa medir_mttd.py
# (Agenda-Silenciosa, Pagos-Lentos, CRM-Oportunidades-Huerfanas y Pagos-Fallidos)
aws cloudwatch describe-alarm-history --alarm-types MetricAlarm --history-item-type StateUpdate --output json > evidencias/alarm_history.json
python3 scripts/medir_mttd.py --bitacora evidencias/bitacora/bitacora_incidente_<marca>.csv \
  --historial evidencias/alarm_history.json --prometheus http://localhost:9090

# 99. Limpieza al terminar la grabación
CONFIRMAR=si bash scripts/99_limpiar.sh
```

Para regenerar los dashboards: `python3 scripts/generar_dashboards.py`. `99_limpiar.sh` no elimina la EC2: hay que terminarla desde la consola del Learner Lab, porque el laboratorio cuenta también las instancias detenidas.

Antes de la corrida final se verifica: 10 de 10 targets en `UP`, filtros métricos creados, suscripción SNS confirmada, alarmas en `OK` o `INSUFFICIENT_DATA`, hora anotada con `date -u`, grabación de pantalla activa y sesión del Learner Lab con más de 2 horas restantes.

### 4.10 Limitaciones y riesgos

Los riesgos de severidad alta afectan directamente lo que se puede demostrar:

- **Punto único de falla.** Una sola EC2 aloja la aplicación, Prometheus y Grafana. Si cae, caen los tres. La alarma `Pipeline-Logs` de CloudWatch detecta esa caída desde fuera de la instancia, pero la solución es de contingencia y no de alta disponibilidad. En producción habría que separar el monitoreo (otra instancia o servicios administrados de Prometheus y Grafana), lo cual queda fuera del alcance.
- **Sesión del Learner Lab de unas 4 horas.** La corrida final dura unos 62 minutos. Si la sesión expira o se pierde la conexión SSH, se pierde la corrida. Mitigación: sesión recién iniciada, `tmux`, prueba en seco a x12 y apagado de todas las fallas con Ctrl+C.
- **Tag Editor falla por permisos en el Learner Lab.** El etiquetado se hace por la API de cada servicio. Una SCP preventiva no se puede probar en el Learner Lab. Billing, Cost Explorer y Budgets están limitados, por lo que la proyección de costos usa precios de lista y no facturación real.
- **Red Docker externa `demo_andys` y gateway.** Prometheus resuelve los targets por nombre dentro de la red `demo_andys` del caso. Si la red tiene otro nombre, o el gateway queda fuera de ella, los targets no resuelven y el panel de Infraestructura queda sin datos. Mitigación: `docker network ls` y una captura de Status > Targets con 10 de 10 en `UP` antes de simular.
- **Filtros métricos y suscripción SNS.** Si los filtros se crean después de iniciar la simulación o la suscripción no está confirmada, faltará evidencia de la alarma y de la notificación.

Otras limitaciones, de severidad media o baja, que conviene tener presentes: la disponibilidad base de Pagos está bajo el SLO por el 1 % de errores del proveedor; el p95 en 2 s y 3 s es aproximado por los buckets del histograma; el datasource de CloudWatch en Grafana puede no obtener credenciales desde el contenedor (IMDSv2 con límite de saltos de 1), por lo que el costo en Grafana se calcula con reglas `finops:*`; y la memoria no limita la instancia: `docker stats` muestra unos 376 MiB en uso entre los 11 contenedores, de 3,75 GiB disponibles (Figura 13).

## 5. Conclusiones

El incidente INC-2026-1114 pasó inadvertido durante 188 minutos porque los indicadores que se vigilaban, CPU y disponibilidad HTTP, estaban normales. La falla estaba en un resultado de negocio: la agenda decía guardar visitas que no guardaba. El diseño de este repositorio mueve la detección a ese nivel, con una alarma de CloudWatch sobre un log que existe solo cuando ocurre la falla y con un dashboard de Prometheus y Grafana que muestra el éxito de la agenda por sucursal.

Según el diseño, el tiempo de detección esperado es de 30 a 90 segundos en Prometheus y de 1 a 3 minutos en CloudWatch, contra 188 minutos. Los valores medidos en la corrida final a x12 están en la tabla de la sección 4.7; esta estimación se mantiene para comparar con lo que predijo el diseño.

En términos económicos, el modelo ubica el costo de la observabilidad de laboratorio en unos USD 45,50 al mes, y el punto de equilibrio en menos de un minuto de incidente con el costo de pérdida del post-mortem. El resultado depende de supuestos explícitos (frecuencia anual, horas de implementación, reparto uniforme de la pérdida, precio del dashboard verificado solo de forma indirecta), por lo que se presenta como un orden de magnitud y no como un ROI garantizado.

La arquitectura deja dos problemas abiertos. Uno es el punto único de falla de la EC2. El otro es la disponibilidad de Pagos, que queda bajo su SLO por el 1 % de errores del proveedor; corregirlo requeriría reintentos o un acuerdo distinto con el proveedor, y sería una acción correctiva nueva.
