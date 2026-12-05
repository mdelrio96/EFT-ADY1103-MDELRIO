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

## Fase 0. Configuración única de GitHub (unos 20 minutos)

1. Obtener la IP pública del equipo: `curl -s https://checkip.amazonaws.com`. Se usa como `<ip>/32`.
2. En GitHub, Settings > Secrets and variables > Actions, crear estos **secretos**:

   | Secreto | Valor |
   |---|---|
   | `IP_ADMIN` | `<ip>/32` del paso 1 |
   | `GF_ADMIN_PASSWORD` | contraseña de Grafana (no la del ejemplo) |
   | `CORREO_ALERTAS` | correo de soporte que recibirá las alarmas |
   | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | se cargan en la fase 1 |

3. En la misma pantalla, pestaña **Variables**, crear `RESPONSABLE` = `nombre.apellido` y, si la región no es `us-east-1`, `AWS_REGION`.
4. Alternativa por consola, con GitHub CLI autenticado (`gh auth status`):

   ```bash
   gh secret set IP_ADMIN --body "$(curl -s https://checkip.amazonaws.com)/32"
   gh secret set GF_ADMIN_PASSWORD        # pide el valor sin mostrarlo
   gh secret set CORREO_ALERTAS
   gh variable set RESPONSABLE --body "nombre.apellido"
   ```

5. Subir los cambios del repositorio (`git push`) y revisar en la pestaña Actions que **Validar configuración** termine en verde. Una captura de esa ejecución sirve como evidencia adicional de la pipeline (`c18-pipeline-validar.png`, opcional).

## Fase 1. Al iniciar cada sesión del Learner Lab (5 minutos)

1. Start Lab y esperar el indicador verde. Empezar con más de 2 horas restantes antes de la corrida final.
2. AWS Details > AWS CLI > Show: copiar el bloque en `~/.aws/credentials` del equipo.
3. Cargar las tres credenciales en GitHub:

   ```bash
   gh secret set AWS_ACCESS_KEY_ID     --body "$(aws configure get aws_access_key_id)"
   gh secret set AWS_SECRET_ACCESS_KEY --body "$(aws configure get aws_secret_access_key)"
   gh secret set AWS_SESSION_TOKEN     --body "$(aws configure get aws_session_token)"
   ```

4. Si la IP de la casa cambió desde la última vez, repetir el paso 1 de la fase 0 con `IP_ADMIN`.
5. AWS Details > Download PEM: guardar `labsuser.pem` fuera del repositorio (respaldo para SSH y para descargar evidencias).

## Fase 2. Despliegue por la pipeline (20 a 30 minutos, casi todo espera)

1. Actions > **Desplegar infraestructura (Learner Lab)** > Run workflow > `accion = desplegar`.
2. Esperar el verde. Si falla en el primer paso, las credenciales vencieron: repetir la fase 1.
3. Abrir el correo de `CORREO_ALERTAS` y **confirmar la suscripción de SNS**. Sin esto no llega el correo de la alarma y se pierde la captura `c13`.
4. Consola de AWS > CloudFormation > `andys-eft-monitoreo` > Outputs: anotar la IP pública (no se sube al repositorio).
5. Abrir `http://<ip>:3000` (Grafana, usuario `admin` y la contraseña del secreto) y `http://<ip>:9090` (Prometheus).

## Fase 3. Verificaciones y capturas previas (15 minutos)

Entrar a la EC2 por EC2 > instancia `andys-eft-monitoreo` > Connect > Session Manager. Si Session Manager no responde, usar `ssh -i labsuser.pem ec2-user@<ip>`. Luego:

```bash
sudo su - ec2-user
cd /opt/andys/eft
```

1. **`c01-targets-up.png`**: Prometheus > Status > Targets con 10 de 10 en `UP`. Si alguno está caído, no seguir.
2. **`c06-docker-stats.png`**: `docker stats --no-stream` en la EC2.
3. **`c07-sns-confirmada.png`**: consola de SNS > tópico `andysmotors-alertas` > Subscriptions, estado Confirmed.
4. Revisar que las alarmas estén en `OK` o `INSUFFICIENT_DATA` (CloudWatch > Alarms) y que `docker network ls` muestre `demo_andys`.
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
2. Anotar la hora de inicio en la EC2: `date -u`.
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

## Fase 6. Cierre de evidencias en la EC2 (15 minutos)

1. **`c15-dashboard-cloudwatch.png`**: CloudWatch > Dashboards > `AndysMotors-EFT-Unificado`.
2. **`c14-trazab-7-bitacora.png`**: abrir `evidencias/bitacora/bitacora_incidente_*.csv` y capturar la fila `ON` de `agenda_silenciosa` con su `hora_real_utc`.
3. **`c17-auditoria-tags.png`**: `bash scripts/04_auditar_tags.sh` y capturar la salida.
4. Historial de alarmas y MTTD (`<inicio_utc>` es la hora del paso 2 de la fase 5):

   ```bash
   export AWS_REGION=us-east-1
   aws cloudwatch describe-alarm-history --alarm-types MetricAlarm --history-item-type StateUpdate \
     --start-date <inicio_utc> --end-date "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --output json > evidencias/alarm_history.json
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
| Grafana no abre | Cambió la IP del equipo | Actualizar `IP_ADMIN` y volver a ejecutar `desplegar` (actualiza el Security Group) |
| Targets en `DOWN` | La red `demo_andys` no existe o el caso no levantó | `docker ps` y `docker network ls` en la EC2 |
| No llega el correo de la alarma | Suscripción SNS sin confirmar | Confirmarla antes de simular; no se puede reconstruir después |
