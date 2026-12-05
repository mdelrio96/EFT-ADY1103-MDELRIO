# Taxonomía de tags FinOps

Proyecto: EFT Andys Motors (INC-2026-1114, ADY1103). Acción correctiva AC-6.

Este documento fija las etiquetas que deben llevar los recursos AWS de la solución de observabilidad. La aplica `scripts/03_etiquetar.sh` y la verifica `scripts/04_auditar_tags.sh`. La base es la taxonomía de la EP4, con dos cambios: se agrega el valor `gateway` a `Plataforma` y se crea la clave `AccionCorrectiva`. Los valores provienen del blueprint (`docs/00-blueprint-eft.md`, §7.1) y de los scripts.

## Tags obligatorios

Las seis primeras claves son obligatorias en todo recurso etiquetable. `Name` solo se aplica a EC2, EBS y Security Group.

| Clave | Descripción | Valores permitidos o ejemplo | Se aplica a | Auditoría con `04_auditar_tags.sh` |
|---|---|---|---|---|
| `Proyecto` | Iniciativa a la que se imputa el costo. Formato `Empresa-Iniciativa`. | `AndysMotors-Observabilidad` | Todos los recursos etiquetables | La consulta no filtra por este tag: lista los recursos por tipo y marca `NO` a los que no lo tienen, con `Proyecto` en la columna `Faltan`. |
| `Entorno` | Etapa del ciclo de vida. Lista cerrada, sin tildes. | `Laboratorio`, `Desarrollo`, `Produccion`. El script de etiquetado usa `Laboratorio`. | Todos | Se verifica que la clave exista; no se valida que el valor pertenezca a la lista. |
| `Responsable` | Persona a cargo del recurso. Formato `nombre.apellido`, en minúsculas. | Se recibe por la variable `RESPONSABLE` al ejecutar el script. El valor real no se registra aquí. | Todos | Solo existencia de la clave. |
| `CentroDeCostos` | Centro de costos al que se carga el gasto. Formato `CC-ÁREA-NNN`. | `CC-TI-100` | Todos | Solo existencia de la clave. |
| `Plataforma` | Plataforma de la aplicación que origina el gasto. Minúsculas. | `web`, `stock`, `agenda`, `crm`, `pagos`, `gateway`, `multiple`, `observabilidad` | Todos. `multiple` en EC2, EBS y SG; `observabilidad` en log group, SNS y dashboard; en las alarmas, la plataforma que vigilan. | Existencia de la clave. El valor se copia al CSV para revisarlo. |
| `AccionCorrectiva` | Acción del post-mortem que justifica el gasto. Formato `AC-N`. | `AC-1` a `AC-7`. En uso según los scripts y el blueprint: AC-1 (EC2, EBS, SG), AC-4 (log group, dashboard), AC-5 (tópico SNS), AC-4, AC-5 o AC-7 (alarmas, según el detalle de la tabla de recursos cubiertos). | Todos | Existencia de la clave. El valor se copia al CSV. |
| `Name` | Nombre legible del recurso. Formato `andys-<rol>`. | `andys-eft-monitoreo` (EC2), `andys-eft-raiz` (EBS), `andys-eft-sg` (SG) | Solo EC2, EBS y Security Group | No se audita: la lista de obligatorias del script contiene seis claves y `Name` no está entre ellas. |

Las acciones correctivas, según la tabla de trazabilidad del blueprint (`docs/00-blueprint-eft.md`, §1): AC-1 dashboard de Infraestructura, AC-2 dashboard de Negocio, AC-3 dashboard de Costos y Pérdidas, AC-4 logs centralizados y dashboard unificado, AC-5 alarma de negocio con SNS, AC-6 etiquetado FinOps y AC-7 proyección financiera. Solo AC-1, AC-4, AC-5 y AC-7 aparecen como valor de tag en los scripts.

Los tags de las alarmas se aplican al crearlas, con `--tags` en `put-metric-alarm`, en `scripts/02_configurar_cloudwatch.sh`.

## Recursos cubiertos

| Recurso | Plataforma | AccionCorrectiva | Name |
|---|---|---|---|
| Instancia EC2 | `multiple` | AC-1 | `andys-eft-monitoreo` |
| Volumen EBS adjunto | `multiple` | AC-1 | `andys-eft-raiz` |
| Security Group de la instancia | `multiple` | AC-1 | `andys-eft-sg` |
| Log group `/andysmotors/plataformas` | `observabilidad` | AC-4 | no aplica |
| Tópico SNS `andysmotors-alertas` | `observabilidad` | AC-5 | no aplica |
| Dashboard `AndysMotors-EFT-Unificado` | `observabilidad` | AC-4 | no aplica |
| Alarma `AndysMotors-Agenda-Silenciosa` | `agenda` | AC-5 | no aplica |
| Alarma `AndysMotors-CRM-Oportunidades-Huerfanas` | `crm` | AC-5 | no aplica |
| Alarma `AndysMotors-Pagos-Lentos` | `pagos` | AC-5 | no aplica |
| Alarma `AndysMotors-Pagos-Fallidos` | `pagos` | AC-5 | no aplica |
| Alarma `AndysMotors-Pipeline-Logs` | `observabilidad` | AC-4 | no aplica |
| Alarma `AndysMotors-FinOps-Ingesta-Logs` | `observabilidad` | AC-7 | no aplica |

Los filtros métricos y las métricas personalizadas no admiten tags. Su costo se atribuye por el log group y por la regla de reparto de la EP4 (§8.2).

## Cómo se aplica y se audita

`03_etiquetar.sh` llama a la API de cada servicio (`ec2 create-tags`, `logs tag-resource`, `sns tag-resource`, `cloudwatch tag-resource`), porque Tag Editor falló en la EP4 por permisos del Learner Lab. Se ejecuta desde la EC2 con el rol de instancia, sin credenciales en el código:

```bash
RESPONSABLE=<nombre.apellido> bash scripts/03_etiquetar.sh
```

`04_auditar_tags.sh` consulta `resourcegroupstaggingapi get-resources` filtrando por tipo de recurso (`ec2:instance`, `ec2:volume`, `ec2:security-group`, `logs:log-group`, `sns` y `cloudwatch:alarm`), sin filtrar por el valor de `Proyecto`. Para cada recurso comprueba que existan las seis claves obligatorias y escribe `evidencias/auditoria_etiquetas.csv` con las columnas `Recurso`, `Cumple`, `Faltan`, `Plataforma` y `AccionCorrectiva`. También imprime el total de recursos auditados, los conformes y los no conformes.

Limitaciones de la auditoría: solo detecta claves ausentes, no valores incorrectos. Un recurso con otros tags pero sin `Proyecto` sale como `NO`; uno que nunca tuvo ningún tag no aparece, porque la API solo conoce recursos que tienen o tuvieron alguno. El filtro por tipo no incluye el dashboard de CloudWatch, así que `AndysMotors-EFT-Unificado` queda fuera del CSV aunque `03_etiquetar.sh` lo etiqueta. La SCP de la EP4 se cita como control preventivo y no puede probarse en el Learner Lab.

## Convención de nombres

- Los valores de `Name` siguen el patrón `andys-<rol>`, en minúsculas y con guiones: `andys-eft-monitoreo`, `andys-eft-raiz`, `andys-eft-sg`.
- Las claves usan PascalCase y no se abrevian. Una clave escrita de otra forma (`proyecto`, `Centro_Costos`) cuenta como ausente para la auditoría.
- Los valores de `Entorno` van sin tildes (`Produccion`), y `Responsable` en minúsculas con formato `nombre.apellido`.
- Los recursos de observabilidad usan el prefijo `andysmotors` (`andysmotors-alertas`, `/andysmotors/plataformas`) o `AndysMotors-` (`AndysMotors-EFT-Unificado`).

- Las alarmas siguen el patrón `AndysMotors-<Plataforma>-<Condición>` (`AndysMotors-Agenda-Silenciosa`, `AndysMotors-Pagos-Lentos`); las dos de observabilidad usan el área en lugar de la plataforma (`AndysMotors-Pipeline-Logs`, `AndysMotors-FinOps-Ingesta-Logs`).

### Por qué importan para FinOps

Los informes de costos agrupan el gasto por el valor exacto de cada tag. Si un mismo valor aparece escrito de dos formas, el gasto se reparte en dos líneas y ninguna refleja el total. `Proyecto` y `CentroDeCostos` permiten cargar el costo al área correcta, `Plataforma` permite repartirlo entre las seis plataformas, y `AccionCorrectiva` enlaza cada gasto con la acción del post-mortem que lo originó. Un volumen EBS sin tags, por ejemplo, queda como gasto sin dueño, razón por la que la rúbrica penaliza omitirlo.

Nota abierta: las claves deben activarse como tags de asignación de costos en Billing para que aparezcan en Cost Explorer. El blueprint (R10) indica que Billing y Cost Allocation Tags están limitados en el Learner Lab, por lo que esta activación no se pudo confirmar.
