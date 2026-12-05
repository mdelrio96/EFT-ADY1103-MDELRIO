# Guía para capturar las evidencias del EFT

Esta guía indica qué capturar, con qué comando o pantalla, cómo nombrar el archivo y dónde guardarlo. Cada evidencia corresponde a un `PENDIENTE` del [`README.md`](../README.md) y a un indicador de la pauta. Los comandos los ejecuta el estudiante en la EC2 o en su equipo; esta guía no registra ningún resultado.

Convenciones: `${AWS_REGION}` es la región del Learner Lab, `<correo-soporte>` y `<nombre.apellido>` los define el estudiante. No se versionan credenciales, IPs públicas, IDs de cuenta ni ARNs reales. Si una captura los muestra, se tapan antes de subirla.

## 0. Preparación

### 0.1 Entorno

1. Iniciar una sesión nueva del Learner Lab. La corrida final dura unos 62 minutos y la sesión dura unas 4 horas, así que conviene empezar con más de 2 horas restantes.
2. Ejecutar los scripts 01 y 02 del README (Sección 4.9), en ese orden, y luego 03.
3. Anotar la hora de inicio en UTC: `date -u`. Se usa para el historial de alarmas.
4. Dejar Grafana con refresco de 5 s y con el rango de tiempo fijo al intervalo de la simulación.

### 0.2 Lista bloqueante antes de simular

| Verificación | Cómo se comprueba | Evidencia |
|---|---|---|
| 10 de 10 targets en `UP` | Prometheus, Status > Targets | `c01-targets-up.png` |
| Filtros métricos creados | `aws logs describe-metric-filters --log-group-name /andysmotors/plataformas` | no se captura |
| Suscripción SNS confirmada | `aws sns list-subscriptions-by-topic --topic-arn <arn del tópico>` (estado distinto de `PendingConfirmation`) | `c07-sns-confirmada.png` |
| Alarmas en `OK` o `INSUFFICIENT_DATA` | Consola de CloudWatch, Alarmas | no se captura |
| Red del caso | `docker network ls`, buscar `demo_andys` | no se captura |
| Grabación lista | OBS abierto, ver 0.3 | video completo |

Si algún punto falla, no se simula: los filtros solo cuentan eventos posteriores a su creación y una suscripción pendiente deja la alarma sin correo.

### 0.3 Grabación de pantalla

Se graba la corrida completa en video y los GIFs se recortan después, porque una captura en vivo de tres pestañas durante 62 minutos es difícil de repetir.

- Herramienta sugerida: OBS Studio, captura de pantalla completa o de la ventana del navegador.
- Resolución de grabación: 1920x1080 a 30 fps, formato MKV o MP4. Guardar el archivo fuera del repositorio (pesa varios cientos de MB).
- Con un solo monitor, alternar entre las pestañas de Grafana (Infraestructura, Negocio, Costos) y CloudWatch según la tabla del punto 0.4. Con dos monitores, dejar CloudWatch en el segundo.
- Dejar visible la hora del sistema (barra de tareas) en la grabación, o la hora de Grafana en UTC, para poder cruzarla con la bitácora. La EC2 usa UTC y el equipo del estudiante probablemente la hora de Chile; declarar cuál se muestra.

### 0.4 Qué pestaña mostrar y cuándo

Tiempos esperados en minutos reales, con la simulación a x6 (misma tabla del README, Sección 4.7). Son tiempos según el diseño, que hay que contrastar con la bitácora real.

| Minuto | Evento | Pestaña a mostrar |
|---|---|---|
| 0 a 10 | Operación normal (línea base) | Las tres, 20 a 30 s cada una |
| 12 | `agenda_silenciosa` ON | Negocio y Costos; después CloudWatch (alarma) |
| 21 | `db_lenta` ON | Infraestructura |
| 27 | `gateway_lento` ON | Infraestructura |
| 32 | `crm_huerfano` ON | Negocio |
| 35 | `gateway_rechazos` ON | Negocio |
| 48 a 58 | Apagado progresivo | Las tres, hasta volver a verde |

## 1. GIFs de los tres dashboards (indicadores 13 y 15)

La pauta pide un GIF o video de cada dashboard reaccionando al incidente. Archivos y contenido:

| Archivo | Dashboard | Qué debe verse | Segmento sugerido de la grabación |
|---|---|---|---|
| `evidencias/gifs/01-infraestructura.gif` | Infraestructura | CPU estable mientras el p95 sube en `db_lenta` y `gateway_lento`; panel de BD degradada pasando a rojo | desde 1 min antes de `db_lenta` (min 20) hasta unos 2 min después de `gateway_lento` (min 29): 9 min reales |
| `evidencias/gifs/02-negocio.gif` | Negocio | Éxito de agenda cayendo a 0 %; brecha entre visitas pedidas y guardadas; CRM y pagos fallidos cambiando de color | desde 1 min antes de `agenda_silenciosa` (min 11) y hasta 1 min después de `gateway_rechazos` (min 35), es decir, hasta el min 36: 25 min reales |
| `evidencias/gifs/03-costos-perdidas.gif` | Costos y Pérdidas | Pérdida en CLP creciendo, pérdida por hora en rojo, comparación con el costo de observar | mismo tramo que el de Negocio |

### 1.1 Parámetros recomendados

- Resolución: 1280 px de ancho (la altura se ajusta). Es suficiente para leer títulos y ejes.
- Cuadros por segundo: 10.
- Duración: 40 s para Infraestructura y Negocio y 30 s para Costos y Pérdidas, ya acelerados (el guion le da 30 s en pantalla al GIF de Costos). El GIF se reproduce en bucle, de modo que cubre el minuto o minuto y medio que el guion le dedica a cada uno. Un GIF de más de 60 s se vuelve ilegible en el README.
- Peso: idealmente menos de 10 MB por GIF, para que GitHub lo cargue sin demora. El límite duro de GitHub es 100 MB por archivo, pero un GIF de ese tamaño no es usable.
- El tramo debe mostrar un antes, un durante y un después, de modo que se vea el cambio de color de los semáforos.

### 1.2 Conversión con ffmpeg

Recortar y convertir un segmento a GIF. `-ss` es el punto de inicio en la grabación (el minuto de la simulación sumado a la hora a la que empezó la grabación) y `-t` la duración del tramo original, en segundos. Si se graba N s y se quiere un GIF de M s, el filtro es `setpts=(M/N)*PTS`. Los tres GIFs:

| GIF | Tramo (min de la simulación) | N (`-t`) | M final | `setpts` |
|---|---|---|---|---|
| `01-infraestructura.gif` | 20 a 29 | 540 s | 40 s | `(40/540)*PTS` (acelera 13,5 veces) |
| `02-negocio.gif` | 11 a 36 | 1500 s | 40 s | `(40/1500)*PTS` (acelera 37,5 veces) |
| `03-costos-perdidas.gif` | 11 a 36 | 1500 s | 30 s | `(30/1500)*PTS` (acelera 50 veces) |

```bash
# <inicio-infra> = hora de la grabación que corresponde al min 20 de la simulación
ffmpeg -ss <HH:MM:SS inicio-infra> -t 540 -i grabacion.mp4 \
  -vf "setpts=(40/540)*PTS,fps=10,scale=1280:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" \
  evidencias/gifs/01-infraestructura.gif

# <inicio-negocio> = hora de la grabación que corresponde al min 11 de la simulación
ffmpeg -ss <HH:MM:SS inicio-negocio> -t 1500 -i grabacion.mp4 \
  -vf "setpts=(40/1500)*PTS,fps=10,scale=1280:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" \
  evidencias/gifs/02-negocio.gif

ffmpeg -ss <HH:MM:SS inicio-negocio> -t 1500 -i grabacion.mp4 \
  -vf "setpts=(30/1500)*PTS,fps=10,scale=1280:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" \
  evidencias/gifs/03-costos-perdidas.gif
```

Los tramos de Negocio y Costos son el mismo, pero deben tomarse de la pestaña de cada dashboard; si se graba una sola pestaña a la vez, se recorta cada GIF del segmento donde esa pestaña estaba a la vista y se recalcula N con la fórmula anterior. Verificar el peso con `ls -lh evidencias/gifs/`. Si un GIF supera los 10 MB, bajar a 960 px (`scale=960:-1`), reducir los fps a 8 o acortar el tramo.

Alternativa sin línea de comandos: ScreenToGif, grabando directamente el navegador a 10 fps, y exportando con paleta de 256 colores.

### 1.3 Revisión de cada GIF

- Se leen los títulos de los paneles y las unidades de los ejes.
- Se ve cambiar al menos un semáforo de color.
- No aparece ninguna IP, contraseña ni ID de cuenta (la barra de direcciones del navegador puede mostrar la IP pública de la EC2: ocultarla o recortar la imagen).
- El README ya incluye los enlaces `![...](evidencias/gifs/<nombre>.gif)`; con el nombre exacto, las imágenes aparecen sin editar el README.

## 2. Capturas de pantalla

Formato PNG, resolución nativa (no reducir por debajo de 1280 px de ancho). Se guardan en `evidencias/capturas/`. Nombre de archivo en minúsculas, con prefijo numérico para que queden ordenadas.

### 2.1 Prometheus y PromQL (indicadores 3 y 4)

| Archivo | Qué mostrar | Cómo obtenerlo |
|---|---|---|
| `c01-targets-up.png` | Los 10 targets en `UP`, antes de simular | Prometheus, Status > Targets. Si la lista no cabe, dos capturas con sufijo `-a` y `-b` |
| `c02-promql-cpu.png` | Consulta Q1 con el gráfico y la expresión visibles | Prometheus, pestaña Graph, pegar la consulta Q1 del README (Sección 4.3) |
| `c03-promql-p95.png` | Q4 durante `db_lenta` o `gateway_lento` | `servicio:http_latencia_p95:1m` |
| `c04-promql-dependencia.png` | Q6 durante `gateway_lento` | `topk(3, destino:dependencia_latencia_p95:1m)` |
| `c05-promql-bd-transversal.png` | Q7 durante `db_lenta` | La consulta con `count(... > 0.5) >= 3` |
| `c06-docker-stats.png` | Consumo de memoria de los contenedores | En la EC2: `docker stats --no-stream` |
| `c16-alertas-prometheus.png` | Alertas de Prometheus en estado `firing` | Prometheus, Status > Alerts, tomada durante la simulación |

Las capturas de PromQL deben mostrar la consulta completa y el eje del gráfico. La captura de `docker stats` sustenta el presupuesto de memoria, hoy un supuesto del diseño.

### 2.2 Trazabilidad de la métrica personalizada (indicador 14, 18 % de la nota)

Es la evidencia de mayor peso. Se sigue un mismo `request_id` durante los siete pasos. Conviene elegir el `request_id` en el paso 1 y buscarlo después en los demás.

| Archivo | Paso | Cómo obtenerlo |
|---|---|---|
| `c08-trazab-1-log-local.png` | Línea JSON en el log local de Agenda | En la EC2: `grep -m1 'descartado' /var/log/andysmotors/agenda.log` (o `tail -f` durante la falla) |
| `c09-trazab-2-log-stream.png` | La misma línea en CloudWatch Logs | Consola de CloudWatch, Log groups, `/andysmotors/plataformas`, stream `agenda`; buscar el `request_id` |
| `c10-trazab-3-test-metric-filter.png` | El patrón del filtro reconoce la línea | `aws logs test-metric-filter --filter-pattern '{ $.mensaje = "agendamiento descartado sin persistir" }' --log-event-messages "<línea del paso 1>"` |
| `c11-trazab-4-metrica.png` | Gráfico de la métrica | CloudWatch, Metrics, namespace `AndysMotors`, `AgendamientosDescartados`, estadístico Sum, periodo de 1 minuto |
| `c12-trazab-5-alarma-alarm.png` | Alarma en `ALARM` con su historial | CloudWatch, Alarms, `AndysMotors-Agenda-Silenciosa`, pestaña de historial |
| `c13-trazab-6-correo-sns.png` | Correo recibido | Bandeja de la casilla de soporte; que se vea la hora del mensaje. Abrir la cabecera completa del correo y tomar la hora de recepción |
| `c14-trazab-7-bitacora.png` | Fila `ON` de `agenda_silenciosa` | Abrir `evidencias/bitacora/bitacora_incidente_<marca>.csv` y capturar la fila con `hora_real_utc` |

Después de la simulación, exportar el historial de las alarmas. Se omite `--alarm-name` para que el archivo incluya las cuatro alarmas que `scripts/medir_mttd.py` asocia a los escenarios (`AndysMotors-Agenda-Silenciosa`, `AndysMotors-Pagos-Lentos`, `AndysMotors-CRM-Oportunidades-Huerfanas` y `AndysMotors-Pagos-Fallidos`):

```bash
aws cloudwatch describe-alarm-history --alarm-types MetricAlarm --history-item-type StateUpdate \
  --start-date <inicio_utc> --end-date <fin_utc> --output json \
  > evidencias/alarm_history.json
```

El script lee la clave `AlarmHistoryItems` de ese JSON y descarta las alarmas que no usa.

Las horas de los pasos 6 y 7 se comparan para calcular el MTTD. Si hay desfase entre zonas horarias (UTC en la EC2, hora de Chile en el equipo), declararlo junto a la captura.

El paso 6 (correo SNS) requiere haber confirmado la suscripción antes de simular. Si el correo no llega, no hay forma de reconstruirlo después.

### 2.3 CloudWatch y FinOps (indicadores 6, 8 y 16)

| Archivo | Qué mostrar | Cómo obtenerlo |
|---|---|---|
| `c07-sns-confirmada.png` | Suscripción en estado Confirmed | Consola de SNS, tópico `andysmotors-alertas`, Subscriptions |
| `c15-dashboard-cloudwatch.png` | Dashboard `AndysMotors-EFT-Unificado` con datos de la simulación, tomado hacia el final de la corrida | CloudWatch, Dashboards. Si no cabe en una pantalla, capturar dos mitades (`-a`, `-b`) |
| `c17-auditoria-tags.png` | Salida de la auditoría de tags | `bash scripts/04_auditar_tags.sh`; adjuntar también `evidencias/auditoria_etiquetas.csv` |

Revisar en `c15` que los widgets de Logs Insights muestren datos y que la lista de alarmas aparezca en su estado final.

## 3. Bitácora y resultados (carpeta `evidencias/bitacora/` y raíz de `evidencias/`)

| Archivo | Origen |
|---|---|
| `evidencias/bitacora/bitacora_incidente_<marca>.csv` | Lo genera `simular_incidente.py` con la opción `--salida evidencias/bitacora/` |
| `evidencias/bitacora/trafico_*.log` | Registro de tráfico que produce el mismo script (verificar los nombres reales al terminar la corrida) |
| `evidencias/alarm_history.json` | Comando del punto 2.2 |
| `evidencias/mttd_resultados.csv` | `python3 scripts/medir_mttd.py --bitacora ... --historial ... --prometheus http://localhost:9090` |
| `evidencias/auditoria_etiquetas.csv` | `bash scripts/04_auditar_tags.sh` |

Revisar cada CSV antes de subirlo: no debe contener IDs de cuenta, IPs ni ARNs reales. El historial de alarmas puede incluir el ARN de la alarma, que contiene el ID de cuenta; reemplazarlo por `<ARN>` o `arn:aws:cloudwatch:${AWS_REGION}:<cuenta>:alarm:...` antes de subirlo.

## 4. Orden recomendado de trabajo

1. Preparación y lista bloqueante (puntos 0.1 y 0.2); capturas `c01`, `c06` y `c07`.
2. Prueba en seco a x12 (unos 31 minutos): validar que los paneles cambian de color y que la alarma dispara. No se usan estas capturas como evidencia final, salvo que salgan completas.
3. Corrida final a x6 con OBS grabando.
4. Durante la corrida: `c02` a `c05`, `c08` a `c14`, `c16`.
5. Al terminar: `c15`, `c17`, historial de alarmas, medición de MTTD.
6. Recortar los tres GIFs desde la grabación.
7. Ejecutar `CONFIRMAR=si bash scripts/99_limpiar.sh` y terminar la EC2 desde la consola del Learner Lab.
8. Revisar que el README muestre las imágenes y reemplazar cada bloque `PENDIENTE` por la evidencia o por el resultado real.

## 5. Checklist final

Marcar cuando el archivo exista en el repositorio.

**GIFs** (`evidencias/gifs/`)
- [ ] `01-infraestructura.gif`
- [ ] `02-negocio.gif`
- [ ] `03-costos-perdidas.gif`

**Capturas** (`evidencias/capturas/`)
- [ ] `c01-targets-up.png`
- [ ] `c02-promql-cpu.png`
- [ ] `c03-promql-p95.png`
- [ ] `c04-promql-dependencia.png`
- [ ] `c05-promql-bd-transversal.png`
- [ ] `c06-docker-stats.png`
- [ ] `c07-sns-confirmada.png`
- [ ] `c08-trazab-1-log-local.png`
- [ ] `c09-trazab-2-log-stream.png`
- [ ] `c10-trazab-3-test-metric-filter.png`
- [ ] `c11-trazab-4-metrica.png`
- [ ] `c12-trazab-5-alarma-alarm.png`
- [ ] `c13-trazab-6-correo-sns.png`
- [ ] `c14-trazab-7-bitacora.png`
- [ ] `c15-dashboard-cloudwatch.png`
- [ ] `c16-alertas-prometheus.png`
- [ ] `c17-auditoria-tags.png`

**Datos** (`evidencias/`)
- [ ] `bitacora/bitacora_incidente_<marca>.csv`
- [ ] `bitacora/trafico_*.log`
- [ ] `alarm_history.json`
- [ ] `mttd_resultados.csv`
- [ ] `auditoria_etiquetas.csv`

**Revisión**
- [ ] Ningún archivo muestra credenciales, IPs públicas, ID de cuenta ni ARNs reales.
- [ ] Los GIFs pesan menos de 10 MB y se leen los títulos y unidades.
- [ ] Cada bloque `PENDIENTE` del README fue reemplazado o eliminado.
- [ ] El MTTD declarado en el README coincide con `mttd_resultados.csv`.
- [ ] Los enlaces del README abren en GitHub (probar con el repositorio publicado).
- [ ] La EC2 está terminada y `99_limpiar.sh` se ejecutó.
