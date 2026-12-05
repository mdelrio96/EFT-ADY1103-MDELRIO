# Explicación línea por línea de `amazon-cloudwatch-agent.json` (AC-4)

El formato JSON no admite comentarios, así que cada clave del archivo se explica aquí en el mismo orden en que aparece. El archivo se carga en la EC2 con `scripts/02_configurar_cloudwatch.sh` (paso 2).

| Clave | Valor | Para qué sirve |
|---|---|---|
| `agent.metrics_collection_interval` | `60` | El agente envía sus métricas del sistema cada 60 s. Es la resolución estándar y la más barata. |
| `agent.run_as_user` | `root` | Hace falta para leer `/var/log/andysmotors/`, donde los contenedores escriben como root. |
| `agent.omit_hostname` | `true` | No agrega la dimensión `host`. Así las métricas quedan solo con `InstanceId` y no se multiplican las series (cada serie es una métrica personalizada cobrada). |
| `metrics.namespace` | `CWAgent` | Espacio de nombres de las métricas del sistema. Las métricas de negocio van aparte, en `AndysMotors`. |
| `metrics.append_dimensions.InstanceId` | `${aws:InstanceId}` | El agente reemplaza la variable por el ID real de la instancia al iniciar. No queda ningún ID escrito en el repositorio. |
| `metrics_collected.mem.measurement` | `mem_used_percent` | Memoria usada (%). EC2 no la publica por defecto; se usa en el widget "CPU verde, negocio rojo". |
| `metrics_collected.disk.measurement` | `used_percent` | Disco usado (%). |
| `metrics_collected.disk.resources` | `["/"]` | Solo el volumen raíz, para no pagar una métrica por cada montaje de Docker. |
| `metrics_collected.disk.drop_device` | `true` | Quita la dimensión `device`, que cambia entre reinicios (`nvme0n1p1`, `xvda1`). |
| `logs.force_flush_interval` | `5` | El agente envía los logs cada 5 s. Esto baja el MTTD, porque la alarma ve el evento antes. |
| `collect_list[].file_path` | `/var/log/andysmotors/<servicio>.log` | Uno por plataforma (web, stock, agenda, crm, pagos, gateway). Los contenedores del caso escriben ahí gracias a `LOG_DIR`. |
| `collect_list[].log_group_name` | `/andysmotors/plataformas` | Un solo log group centralizado. Permite un único filtro métrico por patrón y una sola consulta de Logs Insights para las 6 plataformas. |
| `collect_list[].log_stream_name` | nombre de la plataforma | Un stream por plataforma. Así se sabe de dónde viene cada línea sin leer el JSON. |
| `collect_list[].retention_in_days` | `30` | Rotación de logs a 30 días: coincide con la ventana mensual del presupuesto de error y limita el costo de almacenamiento. |
| `collect_list[].filters[].type` | `exclude` | Descarta líneas antes de enviarlas (no se paga su ingesta). |
| `collect_list[].filters[].expression` | `"ruta":"/metrics"` | Regex que descarta el registro de cada scrape de Prometheus (6 por minuto por plataforma). Las líneas de `/health` se conservan porque alimentan la alarma `AndysMotors-Pipeline-Logs` (heartbeat). |

Notas:
- El log group se crea **antes** de iniciar el agente con `aws logs create-log-group --tags ...`. Si lo crea el agente, nace sin etiquetas FinOps.
- Sintaxis de `filters`: verificar con `amazon-cloudwatch-agent-ctl -a status` que el agente arrancó sin error de configuración.
- No hay credenciales: el agente usa el rol `LabInstanceProfile` de la EC2.
