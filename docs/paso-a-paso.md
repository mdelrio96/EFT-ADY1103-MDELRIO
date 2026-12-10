# Paso a paso de la ejecución del EFT

Lista de tareas que realiza el estudiante, en orden, desde la configuración de GitHub hasta la entrega. La infraestructura se crea con la pipeline de GitHub Actions; las capturas, los GIFs y la simulación se hacen a mano. El detalle de cada captura está en [`guia-evidencias-y-gifs.md`](guia-evidencias-y-gifs.md).

Tiempo total estimado: 4 a 5 horas, repartidas en dos sesiones del Learner Lab (una de prueba y una final).

## Cómo funciona la pipeline

| Workflow | Cuándo corre | Qué hace |
|---|---|---|
| [`validar.yml`](../.github/workflows/validar.yml) | En cada push a `main` | Revisa sintaxis de scripts y Python, `promtool check config`, `docker compose config`, `cfn-lint` de la plantilla y que los dashboards JSON coincidan con su generador. No usa AWS |
| [`desplegar.yml`](../.github/workflows/desplegar.yml) | A mano, opción `desplegar` | Crea la pila [`infra/ec2-monitoreo.yaml`](../infra/ec2-monitoreo.yaml) (EC2 t3.medium, disco gp3 de 20 GB, Security Group), espera el arranque y ejecuta los scripts 01 a 04 dentro de la EC2 por SSM |
| `desplegar.yml` | A mano, opción `destruir` con `confirmar = si` | Ejecuta `99_limpiar.sh` en la EC2 y borra la pila, lo que termina la instancia |

El Learner Lab no deja crear roles IAM, así que GitHub no puede usar OIDC. La pipeline usa las credenciales temporales del laboratorio, guardadas como secretos, y hay que renovarlas en cada sesión. Los logs de Actions de un repositorio público son públicos: la pipeline enmascara el ID de cuenta, el ID de la instancia y la IP, y no publica la IP en el resumen.

## Fase 0. Antes de empezar (5 minutos, una sola vez)

1. Tener a mano: contraseña de Grafana (la eliges tú) y correo de soporte para las alarmas.
2. Subir los workflows si aún no están en GitHub (ya están en `main`). Revisar en la pestaña **Actions** que **Validar configuración** esté en verde.

Los datos de la EC2 no se cargan en GitHub antes de desplegar: se escriben en el formulario de la fase 2.

## Fase 1. Al iniciar cada sesión del Learner Lab (5 minutos)

1. Start Lab y esperar el indicador verde. Empezar con más de 2 horas restantes antes de la corrida final.
2. AWS Details > AWS CLI > Show: copiar el bloque en `~/.aws/credentials` del equipo.
3. Cargar las tres credenciales en GitHub:

   ```bash
   gh secret set AWS_ACCESS_KEY_ID     --body "$(aws configure get aws_access_key_id)"
   gh secret set AWS_SECRET_ACCESS_KEY --body "$(aws configure get aws_secret_access_key)"
   gh secret set AWS_SESSION_TOKEN     --body "$(aws configure get aws_session_token)"
   ```

4. AWS Details > Download PEM: guardar `labsuser.pem` fuera del repositorio (respaldo para SSH y para descargar evidencias).

## Fase 2. Despliegue por la pipeline (20 a 30 minutos, casi todo espera)

1. Actions > **Desplegar infraestructura (Learner Lab)** > Run workflow. Completar el formulario: `accion = desplegar`, `gf_password`, `correo_alertas` y `responsable` (formato `nombre.apellido`).
2. Esperar el verde. Si falla en el primer paso, las credenciales vencieron: repetir la fase 1.
3. Abrir el correo de `CORREO_ALERTAS` y **confirmar la suscripción de SNS**. Sin esto no llega el correo de la alarma y se pierde la captura `c13`.
4. Consola de AWS > CloudFormation > `andys-eft-monitoreo` > Outputs: anotar la IP pública (no se sube al repositorio).
5. Abrir `http://<ip>:3000` (Grafana, usuario `admin` y la contraseña del secreto) y `http://<ip>:9090` (Prometheus).

## Fase 3. Verificaciones y capturas previas (15 minutos)

Entrar a la EC2 por EC2 > instancia `andys-eft-monitoreo` > Connect > Session Manager. Si Session Manager no responde, usar `ssh -i labsuser.pem ec2-user@<ip>`. Luego:

```bash
sudo su - ec2-user
cd /opt/andys/eft
export AWS_REGION=us-east-1
```

Estas tres líneas se repiten en cada terminal nueva de la EC2. Las capturas de pantalla se toman en el equipo (Windows: `Win + Shift + S`) y se guardan en `evidencias/capturas/` del repositorio local.

1. **`c01-targets-up.png`**: en el navegador, `http://<ip>:9090/targets`, con 10 de 10 en `UP`. Si alguno está caído, no seguir. Comprobación por terminal:

   ```bash
   curl -s http://localhost:9090/api/v1/targets | jq -r '.data.activeTargets[] | "\(.health)  \(.labels.job)"' | sort
   ```

2. **`c06-docker-stats.png`**:

   ```bash
   docker stats --no-stream
   ```

3. **`c07-sns-confirmada.png`**: consola de SNS > tópico `andysmotors-alertas` > Subscriptions, estado Confirmed. La alternativa por terminal no muestra el correo ni el ID de cuenta; `True` significa confirmada:

   ```bash
   TOPIC_ARN="$(aws sns list-topics --query "Topics[?ends_with(TopicArn, ':andysmotors-alertas')].TopicArn" --output text)"
   aws sns list-subscriptions-by-topic --topic-arn "$TOPIC_ARN" \
     --query 'Subscriptions[].[Protocol, SubscriptionArn != `PendingConfirmation`]' --output table
   ```

4. Lista bloqueante (no se captura): alarmas en `OK` o `INSUFFICIENT_DATA`, filtros métricos creados y red `demo_andys`.

   ```bash
   aws cloudwatch describe-alarms --alarm-name-prefix AndysMotors- --query 'MetricAlarms[].[AlarmName,StateValue]' --output table
   aws logs describe-metric-filters --log-group-name /andysmotors/plataformas --query 'metricFilters[].filterName' --output table
   docker network ls | grep demo_andys
   ```

5. En Grafana, dejar los tres dashboards abiertos en pestañas, con refresco de 5 s.

## Fase 4. Prueba en seco a velocidad x12 (unos 35 minutos)

Sirve para confirmar que los paneles cambian de color y que la alarma dispara. Sus capturas no se usan, salvo que salgan completas.

```bash
tmux new -s prueba
python3 /opt/andys/ADY1103-Activities/Casos/AndysMotors/eft/scripts/simular_incidente.py \
  --velocidad 12 --salida /opt/andys/eft/evidencias/bitacora/
```

Al terminar, borrar la bitácora de prueba (`rm /opt/andys/eft/evidencias/bitacora/bitacora_incidente_*.csv`) para no confundirla con la final.

## Fase 5. Corrida final a x6 con grabación (unos 65 minutos)

1. Abrir OBS y empezar a grabar la pantalla completa (1920x1080, 30 fps), con el reloj visible.
2. Guardar la hora de inicio en la EC2:

   ```bash
   date -u +%Y-%m-%dT%H:%M:%SZ | tee evidencias/inicio_utc.txt
   ```

3. Lanzar la simulación:

   ```bash
   tmux new -s inc
   python3 /opt/andys/ADY1103-Activities/Casos/AndysMotors/eft/scripts/simular_incidente.py \
     --velocidad 6 --salida /opt/andys/eft/evidencias/bitacora/
   ```

   Si se corta la conexión, volver con `tmux attach -t inc`.

4. Seguir esta tabla. Los minutos son tiempo real desde que parte la simulación (valores de diseño; la bitácora manda):

   | Minuto | Evento | Qué mostrar en pantalla | Capturas en este momento |
   |---|---|---|---|
   | 0 a 10 | Operación normal | Las tres pestañas de Grafana, 20 a 30 s cada una | `c02-promql-cpu.png` (Q1 en Prometheus > Graph) |
   | 12 | `agenda_silenciosa` ON | Negocio y Costos; luego CloudWatch | `c08` línea del log local (`grep -m1 'descartado' /var/log/andysmotors/agenda.log`), anotar el `request_id` |
   | 13 a 16 | Alarma de agenda | CloudWatch | `c09` log stream con el mismo `request_id`, `c10` `test-metric-filter`, `c11` métrica `AgendamientosDescartados`, `c12` alarma en `ALARM`, `c13` correo recibido con su hora |
   | 21 | `db_lenta` ON | Infraestructura | `c03-promql-p95.png`, `c05-promql-bd-transversal.png` |
   | 27 | `gateway_lento` ON | Infraestructura | `c04-promql-dependencia.png` |
   | 28 a 35 | Alertas activas | Prometheus > Alerts | `c16-alertas-prometheus.png` (alguna en `firing`) |
   | 32 | `crm_huerfano` ON | Negocio | (queda en la grabación) |
   | 35 | `gateway_rechazos` ON | Negocio | (queda en la grabación) |
   | 48 a 58 | Apagado progresivo | Las tres pestañas hasta volver a verde | — |

5. Detener la grabación cuando todos los paneles vuelvan a verde.

### Comandos para las capturas durante la simulación

Abrir una **segunda** sesión en la EC2 (la primera queda con la simulación) y repetir las tres líneas del inicio de la fase 3.

**PromQL (`c02` a `c05`)**: en `http://<ip>:9090/graph`, pegar la consulta, pulsar Execute y capturar la pestaña Graph con la consulta visible.

`c02-promql-cpu.png` (minuto 0 a 10):

```promql
100 * sum by (mode) (rate(node_cpu_seconds_total{mode!="idle"}[1m])) / scalar(count(count by (cpu) (node_cpu_seconds_total)))
```

`c03-promql-p95.png` (minuto 21 en adelante):

```promql
servicio:http_latencia_p95:1m
```

`c04-promql-dependencia.png` (minuto 27 en adelante):

```promql
topk(3, destino:dependencia_latencia_p95:1m)
```

`c05-promql-bd-transversal.png` (minuto 21 en adelante):

```promql
count(servicio:http_latencia_p95:1m{servicio=~"stock|agenda|crm|pagos"} > 0.5) >= 3
```

**Trazabilidad (`c08` a `c13`)**, desde el minuto 12, siguiendo un mismo `request_id`:

1. **`c08-trazab-1-log-local.png`**:

   ```bash
   LINEA="$(sudo grep 'agendamiento descartado sin persistir' /var/log/andysmotors/agenda.log | tail -n1)"
   echo "$LINEA"
   echo "$LINEA" | jq -r .request_id
   ```

2. **`c09-trazab-2-log-stream.png`**: CloudWatch > Log groups > `/andysmotors/plataformas` > stream `agenda`, buscar el `request_id` entre comillas. Comprobación por terminal:

   ```bash
   aws logs filter-log-events --log-group-name /andysmotors/plataformas --log-stream-names agenda \
     --filter-pattern "\"$(echo "$LINEA" | jq -r .request_id)\"" --query 'events[].message' --output text
   ```

3. **`c10-trazab-3-test-metric-filter.png`** (usa la variable `LINEA` del paso 1):

   ```bash
   aws logs test-metric-filter \
     --filter-pattern '{ $.mensaje = "agendamiento descartado sin persistir" }' \
     --log-event-messages "$LINEA"
   ```

4. **`c11-trazab-4-metrica.png`**: CloudWatch > Metrics > `AndysMotors` > `AgendamientosDescartados`, estadístico Sum, periodo 1 minuto.
5. **`c12-trazab-5-alarma-alarm.png`**: CloudWatch > Alarms > `AndysMotors-Agenda-Silenciosa` > History, con la alarma en `ALARM`. Comprobación por terminal:

   ```bash
   aws cloudwatch describe-alarms --alarm-names AndysMotors-Agenda-Silenciosa \
     --query 'MetricAlarms[].[AlarmName,StateValue,StateUpdatedTimestamp]' --output table
   ```

6. **`c13-trazab-6-correo-sns.png`**: correo de la alarma en la bandeja, con la hora visible.

**`c16-alertas-prometheus.png`** (minuto 28 a 35): `http://<ip>:9090/alerts`, con alguna alerta en `firing`.

## Fase 6. Cierre de evidencias en la EC2 (15 minutos)

1. **`c15-dashboard-cloudwatch.png`**: CloudWatch > Dashboards > `AndysMotors-EFT-Unificado`.
2. **`c14-trazab-7-bitacora.png`**: capturar el encabezado y la fila `ON` de `agenda_silenciosa` con su `hora_real_utc`:

   ```bash
   cd /opt/andys/eft
   grep -hE 'hora_real_utc|agenda_silenciosa' evidencias/bitacora/bitacora_incidente_*.csv | column -s, -t
   ```

3. **`c17-auditoria-tags.png`**: capturar la salida, tapando el ID de cuenta y los ARN:

   ```bash
   export AWS_REGION=us-east-1
   bash scripts/04_auditar_tags.sh
   ```

4. Historial de alarmas y MTTD (la hora de inicio sale del archivo del paso 2 de la fase 5):

   ```bash
   export AWS_REGION=us-east-1
   aws cloudwatch describe-alarm-history --alarm-types MetricAlarm --history-item-type StateUpdate \
     --start-date "$(cat evidencias/inicio_utc.txt)" --end-date "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --output json > evidencias/alarm_history.json
   python3 scripts/medir_mttd.py --bitacora evidencias/bitacora/bitacora_incidente_*.csv \
     --historial evidencias/alarm_history.json --prometheus http://localhost:9090
   ```

5. Descargar las evidencias al equipo, **antes de destruir**, desde la carpeta del repositorio local:

   ```bash
   scp -i labsuser.pem -r ec2-user@<ip>:/opt/andys/eft/evidencias/bitacora ./evidencias/
   scp -i labsuser.pem ec2-user@<ip>:/opt/andys/eft/evidencias/{alarm_history.json,mttd_resultados.csv,auditoria_etiquetas.csv} ./evidencias/
   ```

6. Reemplazar en `alarm_history.json` el ID de cuenta de los ARN por `<cuenta>` antes de subirlo.

## Fase 7. Destruir la infraestructura (10 minutos)

1. Actions > Desplegar infraestructura > Run workflow > `accion = destruir`, `confirmar = si`.
2. Revisar en CloudFormation que la pila `andys-eft-monitoreo` ya no exista y en EC2 que no queden instancias.

## Fase 8. GIFs y revisión de capturas (1 hora)

1. Recortar los tres GIFs desde la grabación con los comandos de [`guia-evidencias-y-gifs.md`](guia-evidencias-y-gifs.md), sección 1.2:
   - `evidencias/gifs/01-infraestructura.gif`: minutos 20 a 29.
   - `evidencias/gifs/02-negocio.gif`: minutos 11 a 36.
   - `evidencias/gifs/03-costos-perdidas.gif`: minutos 11 a 36.
2. Guardar las capturas en `evidencias/capturas/` con los nombres exactos `c01` a `c17`.
3. Tapar en cada imagen la IP pública, el ID de cuenta y cualquier ARN.
4. Revisar que cada GIF pese menos de 10 MB y que se lean los títulos de los paneles.

## Fase 9. Integración y entrega

1. Avisar que las evidencias están en `evidencias/`. Con eso se insertan en el README, en el guion (los `[COMPLETAR]`) y en la presentación (diapositivas 5 a 8, más las de PromQL y trazabilidad).
2. Ensayar la defensa con cronómetro con [`guion-presentacion.md`](guion-presentacion.md) y [`presentacion-ejecutiva.pptx`](presentacion-ejecutiva.pptx).
3. Commit de las evidencias por separado y push. Verificar en GitHub que las imágenes del README se vean.

## Si algo falla

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El workflow falla en "Verificar sesión" | Credenciales del laboratorio vencidas | Fase 1, pasos 2 y 3 |
| "Esperar arranque de la EC2" agota los intentos | El agente SSM no se registra con `LabInstanceProfile` | Entrar por SSH con `labsuser.pem`, revisar `/var/log/cloud-init-output.log` y ejecutar 01 a 04 a mano (README, sección 4.9) |
| Grafana no abre | La IP pública de la EC2 cambió (se detuvo y arrancó) | Leer la IP nueva en CloudFormation > Outputs o en la consola de EC2 |
| Targets en `DOWN` | La red `demo_andys` no existe o el caso no levantó | `docker ps` y `docker network ls` en la EC2 |
| No llega el correo de la alarma | Suscripción SNS sin confirmar | Confirmarla antes de simular; no se puede reconstruir después |
