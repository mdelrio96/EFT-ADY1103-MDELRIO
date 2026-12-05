# Guion de la defensa oral (reunión ejecutiva)

Duración objetivo: 14 minutos de exposición, con 1 minuto de margen sobre el máximo de 15 que fija la pauta. Se presenta sin consola en vivo, solo con las diapositivas, los GIFs, las capturas y los diagramas del repositorio. El rol es el de consultor que presenta a la gerencia de Andys Motors una inversión en observabilidad.

Este guion usa cifras del post-mortem y del diseño. Donde la cifra dependa de la corrida en AWS, aparece un campo `[COMPLETAR: ...]`. Mientras la corrida no exista, esa parte se dice como valor esperado según el diseño, no como resultado. Decir que algo se midió sin evidencia pierde más puntos que reconocer que está pendiente.

## 1. Preparación

- Presentación en PowerPoint (la pauta lo exige): [`presentacion-ejecutiva.pptx`](presentacion-ejecutiva.pptx), 12 diapositivas con el guion en las notas del orador. Antes de la defensa, insertar los GIFs y las capturas reales en las diapositivas 5 a 8; no depender de abrir el navegador ni AWS.
- Los GIFs se incrustan en las diapositivas o se abren desde una carpeta local. Probar que se reproducen en el equipo de la defensa.
- Tener a mano, abiertos en el visor de imágenes, `docs/diagramas/flujo-trazabilidad-aws.png` y las capturas `c08` a `c14`.
- Ensayar con cronómetro. Si un bloque se pasa, se recorta el bloque 4 (detalle de Infraestructura), nunca el 5 (trazabilidad, 18 % de la nota) ni el 6 (FinOps).

## 2. Tabla de tiempos

| Bloque | Tiempo | Acumulado | Recurso visual | Indicadores de la pauta |
|---|---|---|---|---|
| 1. Apertura y contexto | 1:30 | 1:30 | Diapositiva de título y resumen del incidente | 12 |
| 2. Problema y SLA/SLO afectados | 1:30 | 3:00 | Tabla de SLA/SLO; semáforo | 10, 12 |
| 3. Arquitectura y por qué | 2:00 | 5:00 | Diapositiva de arquitectura (sin diagrama) | 11 |
| 4. Dashboards de Grafana | 3:00 | 8:00 | GIFs 01 y 02; capturas PromQL `c03` a `c05` | 11, 13 |
| 5. Trazabilidad y alarma en CloudWatch | 2:30 | 10:30 | `flujo-trazabilidad-aws.png`; capturas `c08` a `c14` | 10, 14 |
| 6. Costos y FinOps | 2:30 | 13:00 | GIF 03; tabla de costos; ROI | 15, 16 |
| 7. Cierre y decisión | 1:00 | 14:00 | Diapositiva de recomendación | 12, 16 |

## 3. Guion por bloque

El texto está escrito para decirse en voz alta, con frases cortas. No hace falta leerlo literal.

### Bloque 1. Apertura y contexto (0:00 a 1:30)

**Mostrar:** diapositiva de título y una diapositiva con cuatro cifras del incidente.

**Decir:**
"Andys Motors vende autos con cinco sucursales y seis plataformas: web, stock, agenda, CRM, pagos y un gateway hacia el proveedor de pagos. El sábado del incidente INC-2026-1114, la agenda confirmaba visitas que no guardaba. Para el cliente todo funcionaba. Para la empresa, no.

El post-mortem registra tres cifras que ordenan esta presentación: 188 minutos para detectar el problema, 278 minutos hasta resolverlo y CLP 154.843.440 en pérdidas, de los cuales 141.418.440 son ventas. Mi propuesta es una arquitectura de observabilidad que detecte esa clase de falla en minutos. Voy a explicar el problema, la arquitectura, lo que muestran los dashboards, cómo sigo una métrica desde el log hasta el correo, y cuánto cuesta."

### Bloque 2. Problema y SLA/SLO afectados (1:30 a 3:00)

**Mostrar:** tabla de SLA y SLO con tres filas (disponibilidad, latencia p95, éxito de agenda).

**Decir:**
"Los niveles de servicio corporativos son 99,5 % de disponibilidad, p95 de 2 segundos y 99 % de éxito en el agendamiento. El SLA, el piso contractual, es 99 %, 3 segundos y 98 %. En la EP1 la empresa se había fijado metas internas más exigentes: 99,9 %, 1 segundo y 99,5 %.

El indicador más afectado fue el éxito de agenda: cayó a 0 % mientras `agenda_silenciosa` estuvo activa. Con un SLO de 99 %, el presupuesto de error es el 1 % de los agendamientos. Un éxito de 0 % consume ese presupuesto cien veces más rápido de lo previsto, en unas 3 horas del horario comercial.

Lo que hizo invisible la falla es que la infraestructura estaba sana. La CPU no pasó de 46 %, el balanceador veía los backends en verde y la disponibilidad HTTP era normal, porque la agenda respondía 201. Por eso el monitoreo tradicional de servidores no habría servido, y por eso el diseño combina tres planos: infraestructura, aplicación y costos."

**Si falta tiempo:** omitir las metas internas de la EP1 y mencionarlas solo si el docente pregunta.

### Bloque 3. Arquitectura y por qué (3:00 a 5:00)

**Mostrar:** diapositiva con los tres componentes (EC2 con dos planos, monitoreo y CloudWatch) y el límite declarado.

**Decir:**
"La solución corre en una sola instancia EC2 `t3.medium`. Ahí están el caso con sus seis plataformas, el stack de Prometheus, Grafana y node_exporter, y el agente de CloudWatch. Elegí dos planos distintos a propósito.

Prometheus y Grafana dan el tiempo real: infraestructura, tasa y errores de cada plataforma, y métricas de negocio. Cuestan USD 0 en licencias. CloudWatch es el plano administrado: recibe los logs de las seis plataformas, los convierte en métricas con filtros, y alarma y notifica por SNS. Si la instancia cae, CloudWatch lo detecta desde afuera con una alarma de heartbeat.

Esta arquitectura tiene un límite que conviene decir de entrada: la EC2 es un punto único de falla. Es una solución de contingencia dentro del Learner Lab, no una alta disponibilidad. En producción separaría el monitoreo de la aplicación. Esa decisión es parte de la propuesta, no una omisión.

Y hay una decisión técnica sobre la red: Prometheus se une a la red Docker del caso y resuelve los servicios por nombre. Así no hay IPs escritas en la configuración, que cambian con cada despliegue."

### Bloque 4. Dashboards de Grafana (5:00 a 8:00)

**Mostrar:** GIF de Infraestructura (1 min en pantalla), GIF de Negocio (1,5 min en pantalla), una captura PromQL (30 s). Los GIFs duran 40 s y se reproducen en bucle mientras se habla.

**Decir, sobre el GIF de Infraestructura (`01-infraestructura.gif`):**
"Este dashboard es técnico. Arriba, los targets activos y la CPU por modo. Abajo, la latencia p95 por plataforma y las dependencias. Fíjense en la CPU: se mantiene plana mientras empiezan a subir las latencias. Cuando entra `db_lenta`, tres plataformas con base de datos suben a la vez; la consulta de base de datos transversal lo cuenta y el panel pasa de verde a rojo. Cuando entra `gateway_lento`, la dependencia de pagos hacia el proveedor sube a entre 3 y 8 segundos y el color cambia. El mensaje es que la causa no es CPU ni memoria, sino una dependencia."

**Decir, sobre el GIF de Negocio (`02-negocio.gif`):**
"Este dashboard está escrito para el gerente comercial. La pregunta del título es: ¿se guardan las visitas que agendan los clientes? Aquí está la brecha: la línea de visitas pedidas sigue subiendo, y la de visitas guardadas cae a cero. El panel grande pasa a rojo cuando el éxito baja de 98 %, que es el SLA. Más abajo se ven las oportunidades del CRM sin cliente y la tasa de pagos fallidos pasando de verde a rojo sobre 10 %."

**Decir, sobre PromQL (captura `c03`, `c04` o `c05`):**
"Las consultas excluyen `/metrics` y `/health`, que de otro modo inflan la disponibilidad. El p95 se precalcula con recording rules, para que los tres dashboards, las alertas y el script de medición compartan una misma definición y la instancia no recalcule cuantiles en cada refresco."

**Reconocer limitaciones (10 segundos):** "Los buckets del histograma no tienen borde en 2 ni en 3 segundos, así que el p95 en esos valores es una interpolación; lo complemento con un indicador exacto bajo 2,5 segundos."

[COMPLETAR: confirmar que lo narrado coincide con lo que realmente muestran los GIFs una vez grabados. Si un panel no reaccionó como se espera, decirlo y explicar por qué.]

### Bloque 5. Trazabilidad y alarma en CloudWatch (8:00 a 10:30)

Es el bloque de mayor peso (18 % de la nota). Se recorre un mismo `request_id`, con una captura por paso.

**Mostrar:** `flujo-trazabilidad-aws.png` en pantalla, y luego `c08` a `c14` en secuencia.

**Decir:**
"Sigo un solo evento de punta a punta. Paso 1: la plataforma Agenda escribe en su log local una línea JSON con el mensaje 'agendamiento descartado sin persistir'. Aquí está, con su `request_id`. Paso 2: el agente de CloudWatch la envía al log group central, y aquí está la misma línea en el stream de agenda. Paso 3: el filtro métrico reconoce el patrón; esta es la prueba con `test-metric-filter` sobre esa misma línea. Paso 4: la línea se convierte en un punto de la métrica `AgendamientosDescartados`. Paso 5: la alarma pasa a `ALARM`. Paso 6: llega el correo a soporte, con esta hora. Y paso 7: la bitácora marca esta hora como el inicio de la falla. La diferencia entre el paso 6 y el 7 es el tiempo de detección."

**Por qué ese umbral (indicador 10):**
"La alarma se dispara con un solo evento por minuto. Parece agresivo, pero un agendamiento descartado no existe en operación normal: cada uno es un cliente con una reserva falsa, que el post-mortem valoriza en CLP 279.720. Un umbral de 'sobre cierto porcentaje' habría tardado más. En cambio para pagos fallidos exijo 3 periodos seguidos sobre 10 %, porque ahí sí hay ruido normal, cercano al 5 %. Un umbral distinto por tipo de falla, según su ruido natural. Y una alarma más protege a las demás: si dejan de llegar logs, `Pipeline-Logs` alarma."

**Tiempo de detección:**
"[COMPLETAR: MTTD medido, de `mttd_resultados.csv`: ___ s en Prometheus y ___ s en CloudWatch; equivalente a ___ min del incidente, contra 188.] Si la corrida no se completó, decir: según el diseño, el tiempo esperado es de 30 a 90 segundos en Prometheus y de 1 a 3 minutos en CloudWatch; es una estimación y la medición queda pendiente."

**Aclaración honesta:** "El MTTD se mide en tiempo real, porque la simulación va a velocidad x6 pero el pipeline de CloudWatch no se acelera. Para compararlo con el incidente lo multiplico por 6, lo que da una cota pesimista."

### Bloque 6. Costos y FinOps (10:30 a 13:00)

**Mostrar:** GIF 03 (30 s), tabla de costo mensual, tabla de ROI.

**Decir, sobre el GIF de Costos (`03-costos-perdidas.gif`):**
"Este dashboard está escrito para finanzas. Muestra la pérdida en pesos creciendo a medida que avanza la falla, en tres componentes: visitas falsas, clientes sin vendedor y reservas sin pagar. Y la pérdida por hora, que supera los CLP 279.720 por hora apenas se pierde un agendamiento. Al lado, el costo de observar."

**Decir, sobre el costo:**
"El costo mensual proyectado de toda la solución es de USD 45,50, unos CLP 43.000 al mes, calculado 24x7 con precios de lista de AWS y sin capa gratuita. Casi todo es la instancia: USD 30,51. La observabilidad en sí, entre CloudWatch y logs, suma menos de USD 14 al mes. Prometheus y Grafana no tienen costo de licencia. El precio de Logs Insights lo confirmé en la lista oficial de precios de AWS; el del dashboard de CloudWatch, en fuentes secundarias. Juntos suman USD 3,15 al mes y no cambian la conclusión."

**Decir, sobre las etiquetas:**
"Cada recurso lleva seis etiquetas: proyecto, entorno, responsable, centro de costos, plataforma y una propia, `AccionCorrectiva`, que liga cada gasto con la acción del post-mortem que lo justifica. Así finanzas puede responder por qué se gasta cada peso. Apliqué las etiquetas por la API de cada servicio, porque Tag Editor falló en la evaluación anterior por permisos, y la auditoría verifica que ninguna clave falte."

**Decir, sobre el retorno:**
"El impacto del incidente fue de CLP 556.991 por minuto, repartiendo la pérdida total sobre los 278 minutos; es un supuesto de reparto uniforme. Si la detección baja a 10 minutos y se mantienen los 15 de aviso y 75 de mitigación, el incidente duraría 100 minutos y la pérdida evitada sería de unos CLP 99 millones, con un incidente al año como supuesto. Frente a un costo anual de CLP 1,5 millones con implementación, el beneficio base es de unas 65 veces el costo. Con un criterio conservador, que cuenta solo ventas perdidas, mitad de reducción y el costo de una arquitectura de producción, el ROI sigue siendo del 757 %.

La cifra que más importa para la gerencia es otra: un año completo de observabilidad equivale a menos de un minuto de incidente, y a unos 13 minutos a escala de producción. Son supuestos explícitos, y la sensibilidad completa está en el repositorio."

**Frase de FinOps:** "No propongo gastar más en monitoreo: propongo gastar USD 45 al mes para no volver a perder una tarde entera sin saberlo."

### Bloque 7. Cierre y decisión (13:00 a 14:00)

**Mostrar:** diapositiva con tres puntos de decisión y las limitaciones.

**Decir:**
"Pido a la gerencia tres decisiones. Primera: aprobar la alarma de negocio sobre los logs como requisito de todo lanzamiento. Segunda: financiar la separación del monitoreo en producción, porque hoy una sola instancia es un punto único de falla. Tercera: encargar al proveedor de pagos o al equipo un mecanismo de reintentos, porque la disponibilidad de pagos queda bajo su SLO por el 1 % de errores del proveedor, aun sin incidente.

Lo que queda pendiente, y lo digo con claridad: [COMPLETAR según el estado real: la medición del MTTD / la frecuencia anual de incidentes]. Muchas gracias. Quedo atento a las preguntas."

## 4. Posibles preguntas del docente

**1. ¿Por qué usar dos herramientas (Prometheus/Grafana y CloudWatch) en lugar de una?**
Cumplen funciones distintas. Prometheus y Grafana dan el tiempo real, con precisión de 10 segundos y sin costo de licencia, y se usan para infraestructura y RED. CloudWatch sobrevive a una caída de la instancia y sostiene la alarma con notificación, que Prometheus no tiene aquí porque no hay Alertmanager en el laboratorio. Cada una cubre el punto ciego de la otra.

**2. ¿Por qué la alarma de agenda dispara con un solo evento?**
Porque en operación normal ese evento no existe. Un umbral porcentual necesitaría acumular volumen y retrasaría el aviso. El costo de un falso positivo es una revisión; el de un falso negativo, CLP 279.720 por agendamiento.

**3. ¿Qué pasa si se cae la EC2?**
Se caen la aplicación, Prometheus y Grafana. CloudWatch lo detecta con la alarma `Pipeline-Logs`, que trata la ausencia de logs como incumplimiento. Es una solución de contingencia y no de alta disponibilidad; en producción el monitoreo iría separado.

**4. ¿Qué tan confiable es el cálculo del ROI?**
Es un modelo con supuestos declarados: reparto uniforme del impacto en el tiempo, un incidente al año, 40 horas de implementación y un MTTD de 10 minutos. Por eso incluyo un escenario conservador y una tabla de sensibilidad. La conclusión se mantiene aun con la mitad de la frecuencia y un 50 % de reducción. Lo más sólido es el punto de equilibrio: un año de observabilidad equivale a menos de un minuto de incidente.

**5. ¿Los costos son reales?**
Son costos proyectados con precios de lista de AWS consultados el 2026-12-02, no facturados: el Learner Lab limita Billing y Cost Explorer. El 2026-12-05 se confirmó Logs Insights en la AWS Price List API; el dashboard de CloudWatch quedó verificado de forma indirecta. El volumen de logs es un supuesto basado en la medición de la EP3.

**6. ¿Cómo se definieron los umbrales?**
Los de disponibilidad, latencia y agenda vienen de los SLA y SLO del post-mortem y de las metas de la EP1, en cuatro niveles de color. Los de CPU, memoria, disco, CRM y pagos fallidos no tienen datos de la EP1 y son supuestos razonados que deben validarse con la línea base. Los declaro como tales en el README.

**7. ¿Por qué el SLO de latencia de 2 segundos no habría detectado `db_lenta`?**
Porque esa falla deja el p95 cerca de 1 segundo, que está bajo el SLO. Por eso uso la meta interna de la EP1, de 1 segundo, como alerta temprana, y una regla que exige que tres de las cuatro plataformas con base de datos se degraden a la vez.

**8. ¿Hay algo en el diseño que no cumple su propio SLO?**
Sí. Pagos tiene una disponibilidad base cercana al 99,0 % porque el proveedor devuelve 1 % de errores 502 por diseño, así que queda bajo el SLO de 99,5 % aun sin incidente. Está documentado como hallazgo. Corregirlo exige reintentos o renegociar con el proveedor, y sería una acción correctiva nueva.

**9. ¿Por qué el MTTD de la simulación no se compara directamente con los 188 minutos?**
Porque la simulación va a velocidad x6, pero el pipeline de datos no se acelera. El MTTD de la solución es el valor en segundos. Para comparar lo multiplico por 6, que es una cota pesimista.

**10. ¿Por qué los montos de la simulación no coinciden con los del post-mortem?**
Porque el volumen de tráfico simulado es mayor que el del incidente real; con el volumen estimado, la simulación dejaría unos 2.800 agendamientos sin guardar frente a los 486 reales, y ese volumen es un supuesto por verificar. La simulación sirve para demostrar la detección. Para la proyección financiera uso las cifras del post-mortem.

**11. ¿Por qué etiquetar por API y no con Tag Editor?**
Porque Tag Editor falló en la evaluación anterior por permisos del Learner Lab. La API de cada servicio funciona con el rol de la instancia. Los filtros métricos y las métricas personalizadas no admiten tags, y su costo se atribuye por el log group.

**12. ¿Qué haría distinto en producción?**
Separaría el monitoreo de la aplicación en otra instancia o en servicios administrados de Prometheus y Grafana; agregaría Alertmanager o una alarma compuesta para un solo correo por incidente; y activaría las etiquetas de asignación de costos en Billing, algo que no pude confirmar en el Learner Lab.

**13. ¿Usó herramientas de IA?**
Sí, Claude Code (Anthropic), para el diseño, la generación de código y la redacción. Lo declaré al inicio del README. Revisé el contenido y respondo por él.

## 5. Relación con la rúbrica de presentación

| Indicador | Ponderación | Dónde se cubre |
|---|---|---|
| 10. Justificación de alertas | 9 % | Bloque 5, "Por qué ese umbral", y preguntas 2 y 7 |
| 11. Eficacia de la arquitectura | 9 % | Bloques 3 y 4, y pregunta 1 |
| 12. Discurso técnico y gerencial | 9 % | Bloques 1, 2, 6 y 7; alternar términos técnicos con cifras en pesos |
| 13. Dashboards de Grafana | 9 % | Bloque 4, apoyado solo en los GIFs |
| 14. Trazabilidad de la métrica | 18 % | Bloque 5, siete capturas en secuencia |
| 15. Dashboard de Costos | 8 % | Bloque 6, GIF 03 |
| 16. FinOps | 8 % | Bloque 6, bloque 7 y preguntas 4, 5 y 11 |

## 6. Recomendaciones de entrega

- Hablar a la audiencia, no a la diapositiva. Cada vez que se nombre una cifra técnica, traducirla a su efecto en pesos o en clientes.
- No abrir la consola de AWS ni el navegador en vivo, aunque algo falle: la defensa se apoya en lo grabado.
- Si falta una evidencia, nombrar la limitación en una frase y seguir. Inventar o suavizar un resultado ante el docente es peor que declarar que está pendiente.
- Antes de la defensa, reemplazar cada `[COMPLETAR: ...]` de este guion por el dato real o por la frase de valor esperado, y borrar las marcas.
