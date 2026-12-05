# Prompts de IA utilizados

Anexo de la Declaración de uso de IA del [`README.md`](../README.md), según la pauta del EFT (herramienta, propósito y prompts).

## Herramienta y propósito

| Herramienta | Uso |
|---|---|
| Claude Code (Anthropic), CLI en Windows | Coordinó el trabajo por etapas y delegó tareas en subagentes especializados: exploración del workspace, diseño de arquitectura, diagramas, revisión de código, redacción y auditoría contra la pauta |
| Subagentes de Claude Code (`explorador`, `arquitecto`, `diagramador`, `revisor-codigo`, `redactor-tecnico`, `auditor-requisitos`) | Cada uno recibió instrucciones derivadas del prompt principal, con rutas exactas y el resumen de la etapa anterior |

El autor aprobó cada etapa antes de continuar, revisó los archivos generados y decidió qué se conservaba. Ningún prompt incluyó credenciales ni datos de la cuenta AWS.

## 1. Prompt principal (inicio del proyecto, 2026-12-02)

```text
Actúa como **Orquestador Técnico (Lead SRE)** para mi EFT de **ADY1103 — Monitoreo y Observabilidad**, caso **Andys Motors (`INC-2026-1114`: "Sábado de agendas fantasma")** (30% repo público en GitHub + 70% defensa ejecutiva 10–15 min sin consola en vivo).

## REGLAS OBLIGATORIAS DE ORQUESTACIÓN
1. Delega SIEMPRE con la herramienta `Agent` y el `subagent_type` exacto: `explorador`, `arquitecto`, `diagramador`, `revisor-codigo`, `redactor-tecnico`, `auditor-requisitos`.
2. PROHIBIDO usar `Explore` o `general-purpose`, y PROHIBIDO leer el workspace tú mismo en la Etapa 1.
3. No sobreescribas `model` al llamar a `Agent` (usa el de `~/.claude/agents/`).
4. Cada subagente arranca con **contexto vacío**: pásale siempre rutas exactas, parámetros del caso y el resumen de la etapa anterior.
5. **Tú (sesión principal)** coordinas, guardas los diseños de los agentes de solo lectura e implementas los archivos técnicos (`prometheus.yml`, `docker-compose.yml` de monitoreo, CloudWatch Agent, Metric Filter, JSON de los 3 dashboards de Grafana, scripts de tagging/AWS CLI) **100% comentados línea por línea** y sin credenciales.

## Contexto real del caso (repo docente `ADY1103-Activities/Casos/AndysMotors/eft`)
- **Empresa:** Andys Motors (5 sucursales: Santiago Centro, Providencia, Maipú, Concepción, Viña del Mar).
- **Incidente `INC-2026-1114` (14-nov-2026, 10:12–14:50):** 4 fallas encadenadas (`agenda_silenciosa`, `db_lenta`, `gateway_lento`, `crm_huerfano`, `gateway_rechazos`). **0 alertas**, MTTD **3 h 08 min**, MTTR **4 h 38 min**. Impacto directo: **CLP 154.843.440** (≈ USD 162.993; 1 USD = CLP 950; 486 agendamientos perdidos, 163 oportunidades huérfanas, 229/412 pagos fallidos).
- **SLI / SLO / SLA base (09:00–19:00):** Disponibilidad no-5xx (SLO ≥ 99,5% · SLA ≥ 99,0%), Latencia p95 (SLO ≤ 2 s · SLA ≤ 3 s), Éxito negocio agenda confirmados/solicitados (SLO ≥ 99% · SLA ≥ 98%).
- **Parámetros económicos (Sección 4.2, usar en PromQL de Costos):** Agendamiento no confirmado = **CLP 279.720**; Oportunidad huérfana = **CLP 186.480**; Pago fallido sobre tasa normal 4% × 22% abandono = **CLP 1.132.200**.
- **Arquitectura objetivo (AWS Learner Lab):** EC2 `t3.medium` (`LabInstanceProfile`) con HAProxy (`:80`, `:8404`), 6 plataformas (`web:8081`, `stock:8082`, `agenda:8083`, `crm:8084`, `pagos:8085`, `gateway:8086`), Postgres, `node_exporter:9100`, `Prometheus:9090`, `Grafana:3000` + CloudWatch Agent (`/var/log/andysmotors/` → Log Group con retención) → Metric Filter (ej. `"agendamiento descartado sin persistir"`, **nunca** `"escenario de falla modificado"`) → Namespace `AndysMotors` → Alarma CloudWatch → Amazon SNS (correo confirmado).
- **Alcance técnico:** Acciones **AC-1 a AC-7** (AC-8 a AC-10 solo se mencionan en análisis). Simulación con `scripts/simular_incidente.py` y medición de MTTD con `bitacora_incidente_*.csv`.

## Flujo por compuertas (no saltar etapas)
- **Etapa 1:** Invoca `Agent(subagent_type="explorador")` para inspeccionar el workspace local (pauta oficial AVA, avances previos EP1–EP4 si existen para SLOs/Tags, y si `ADY1103-Activities` ya está clonado). Repórtame qué encontró y si falta algo.
- **Etapa 2:** Invoca `Agent(subagent_type="arquitecto")` pasándole el reporte de `explorador` + los parámetros reales de arriba para diseñar el blueprint completo: estrategia de red Docker/Prometheus, umbrales por color según SLO/SLA, ≥3 consultas PromQL optimizadas (infra + RED + negocio + valorización CLP), pipeline CloudWatch→Metric Filter→Alarma→SNS, spec de los 3 dashboards (Infraestructura, Negocio, Costos y Pérdidas; ≥3 tipos de panel c/u) y taxonomía FinOps + ROI anual con precios AWS verificados en web. **Guarda `docs/00-blueprint-eft.md` y espera mi aprobación.**
- **Etapa 3 (en paralelo tras aprobación):**
  - Tú implementas todos los archivos técnicos 100% comentados línea por línea (sin credenciales).
  - Invoca `Agent(subagent_type="diagramador")` pasándole `docs/00-blueprint-eft.md` para generar y validar visualmente `docs/diagramas/arquitectura-andysmotors-tobe.png` y `flujo-trazabilidad-aws.png` (+ `.drawio`).
- **Etapa 4:** Invoca `Agent(subagent_type="revisor-codigo")` sobre todos los archivos técnicos implementados (sintaxis, PromQL, comentarios línea por línea, cero credenciales) y corrige hallazgos.
- **Etapa 5:** Invoca `Agent(subagent_type="redactor-tecnico")` pasándole blueprint, rutas y diagramas para crear `README.md` (con **Declaración de uso de IA** al inicio + Introducción, Planteamiento con SLA/SLO, Objetivos, Desarrollo con enlaces a diagramas y placeholders de GIFs/capturas/bitácora CSV, Conclusiones), `docs/guia-evidencias-y-gifs.md` y `docs/guion-presentacion.md` (10–15 min sin consola en vivo).
- **Etapa 6:** Invoca `Agent(subagent_type="auditor-requisitos")` contra la pauta EFT y el checklist de AC-1 a AC-7, y cierra cualquier brecha.

## Acción inmediata
Ejecuta AHORA ÚNICAMENTE la **Etapa 1** llamando a `Agent(subagent_type="explorador")`. No leas archivos tú mismo.
```

## 2. Prompts de seguimiento

Mensajes del autor durante el desarrollo, en orden cronológico. Las respuestas cortas ("sí", "lanza el paso 4") aprobaban la etapa que se había propuesto en el turno anterior.

| Fecha (UTC) | Prompt | Efecto |
|---|---|---|
| 2026-12-03 00:33 | Continúa con la Etapa 2 | Diseño del blueprint `docs/00-blueprint-eft.md` |
| 2026-12-03 01:28 | Aprobado, continúa con la Etapa 3 | Implementación de archivos técnicos y diagramas |
| 2026-12-05 02:14 | crea un archivo recap.md en esta misma carpeta, con lo realizado, e indica los pasos pendientes a seguir. Se realizará la limpieza de este chat para ahorrar un poco de tokens. | Resumen de estado entre sesiones (archivo local, fuera del repositorio) |
| 2026-12-05 04:42 | lee el archivo recap.md y continua con lo pendiente | Retoma del trabajo |
| 2026-12-05 04:43 | ya está encendido docker desktop | Validación de `prometheus.yml` con `promtool` |
| 2026-12-05 04:44 | sí, lanza el revisor-codigo | Etapa 4, revisión de código |
| 2026-12-05 04:46 | se generó el repositorio git@github.com:mdelrio96/EFT-ADY1103-MDELRIO.git donde se adjuntarán todas las evidencias técnicas solicitadas por la evaluación | Configuración del remoto |
| 2026-12-05 04:47 | si, pero recuerda no aparecer como colaborador del repositorio | Commits `c7e9eb4` y `92a7086`, solo con la autoría del estudiante |
| 2026-12-05 04:50 | si | Push al repositorio público |
| 2026-12-05 04:53 | lanza el paso 4 | Etapa 5, documentación |
| 2026-12-05 05:39 | si, lanza la etapa 6 | Auditoría contra la pauta |
| 2026-12-05 05:40 | guarda el estado nuevamente en recap.md, para poder volver a cargar al momento de volver a iniciar el equipo | Actualización del resumen de estado |
| 2026-12-05 05:46 | luego corrige lo que me indicas, esto dejalo en el recap.md para poder revisarlo después. | Registro de brechas de la auditoría |
| 2026-12-05 19:47 | lee recap.md y corrige lo pendiente | Cierre de brechas 4 a 17 y verificación de precios |
| 2026-12-05 19:55 | lee recap.md y corrige lo pendiente. | Este anexo y la presentación ejecutiva |

## 3. Instrucciones a los subagentes

La sesión principal redactó las instrucciones de cada subagente a partir del prompt principal. Todas siguieron el mismo patrón: rutas exactas de los archivos, parámetros del caso, resumen de la etapa anterior, archivos prohibidos (credenciales, `terraform.tfvars`, PDF) y formato del informe de vuelta. Por ejemplo, para la verificación de precios de la etapa de cierre:

```text
Verifica en la página oficial de precios de Amazon CloudWatch (https://aws.amazon.com/cloudwatch/pricing/), región US East (N. Virginia), dos precios vigentes:
1. Dashboard personalizado de CloudWatch: precio por dashboard al mes (el supuesto actual es USD 3,00; indica también cuántos dashboards gratuitos incluye la capa gratuita y con cuántas métricas).
2. CloudWatch Logs Insights: precio por GB de datos escaneados (supuesto actual USD 0,005/GB).
Si la página no carga, usa búsqueda web con fuentes de AWS. Luego lee finops/costo-observabilidad.csv (solo léelo, no lo edites) y dime qué filas usan esos precios y si el total mensual (USD 45,50) cambia con los precios confirmados.
```
