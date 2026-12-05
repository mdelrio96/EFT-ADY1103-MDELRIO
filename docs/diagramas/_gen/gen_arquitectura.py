import sys, html
sys.path.insert(0, __file__.rsplit('\\', 1)[0])
from lib import *

OUT = sys.argv[1]
d = D(2060, 1480)
Y = 100  # desplazamiento vertical del contenido dentro del marco AWS
AWS = '#232F3E'; BLUE = '#147EBA'; PINK = '#E7157B'; ORG = '#D86613'

d.text('t1', lab(('b', 'Arquitectura TO-BE · Andys Motors (INC-2026-1114)')), 330, 8, 1400, 34, font=22)
d.text('t2', 'Monitoreo y observabilidad EFT ADY1103 · una sola EC2 con Prometheus + Grafana, y CloudWatch como plano administrado', 330, 44, 1400, 24, font=13, color='#555555')

# ---- Marco AWS
d.group('aws', 'AWS Learner Lab · región us-east-1', 230, 170, 1780, 1050, gr='group_aws_cloud', stroke=AWS)

# ---- Usuarios
d.icon('users', 'users', 60, 302, 56, cat='users')
d.text('ulist', lab(('b', 'Usuarios de las 5 sucursales'), 'Santiago Centro', 'Providencia', 'Maipu', 'Concepcion', 'Vina del Mar'), 14, 362, 200, 110, font=11)

# ---- EC2
d.group('ec2', 'EC2 t3.medium · Amazon Linux 2023 · LabInstanceProfile · 20 GiB gp3', 270, 110 + Y, 1170, 900, gr='group_ec2_instance_contents', stroke=ORG, font=12)

# Red docker
d.group('net', 'Red Docker demo_andys', 300, 160 + Y, 520, 500, stroke=BLUE, dashed=1, font=12)
d.box('haproxy', lab(('b', 'HAProxy'), ':80 tráfico · :8404 stats y /metrics'), 330, 200 + Y, 460, 60, fill='#DAE8FC', stroke=BLUE)
d.group('plat', 'Plataformas (contenedores Node)', 320, 330 + Y, 480, 220, stroke=BLUE, fill='#F5F9FF', font=11)
names = [('web', 8081), ('stock', 8082), ('agenda', 8083), ('crm', 8084), ('pagos', 8085), ('gateway', 8086)]
for k, (n, p) in enumerate(names):
    x = 335 + (k % 3) * 155; y = 370 + (k // 3) * 90 + Y
    d.box(n, lab(('b', n), ':%d' % p), x, y, 135, 60, fill='#ffffff', stroke=BLUE)
d.box('pg', lab(('b', 'Postgres'), 'base de datos del caso'), 330, 580 + Y, 200, 60, fill='#E1D5E7', stroke='#9673A6')

d.edge('e_users', 'users', 'haproxy', 'HTTP 80', color=AWS, lx=-30, ly=-14)
d.edge('e_hap_plat', 'haproxy', 'plat', 'HTTP 8081-8086', color=AWS, lx=64, ly=0)
d.edge('e_plat_pg', 'plat', 'pg', 'consultas SQL', color=AWS, exit=(0.229, 1), entry=(0.5, 0), lx=48, ly=0)

# Logs en disco
d.box('logdir', lab(('b', '/var/log/andysmotors/'), 'un log JSON por plataforma'), 330, 720 + Y, 470, 50, fill='#FFF2CC', stroke='#D6B656')
d.edge('e_plat_log', 'plat', 'logdir', 'escriben logs JSON', color=PINK, exit=(0.79, 1), entry=(0.787, 0), lx=62, ly=0)

# CloudWatch Agent
d.icon('agent', 'cloudwatch_2', 350, 825 + Y, 56, cat='mgmt')
d.text('agent_t', lab(('b', 'CloudWatch Agent (host)'), 'lee /var/log/andysmotors/ · flush 5 s'), 300, 885 + Y, 330, 40, font=11)
d.edge('e_log_agent', 'logdir', 'agent', 'lee archivos', color=PINK, exit=(0.102, 1), entry=(0.5, 0), lx=40, ly=-4)

# Stack monitoreo
d.group('mon', 'Stack de monitoreo (red monitoreo)', 960, 160 + Y, 450, 540, stroke='#B85450', dashed=1, font=12)
d.group('graf', 'Grafana :3000', 980, 200 + Y, 410, 140, stroke='#B85450', fill='#FFF8F7', font=11)
for k, nm in enumerate(['Dashboard Infraestructura', 'Dashboard Negocio', 'Dashboard Costos y Pérdidas']):
    d.box('db%d' % k, lab(('b', nm)), 990 + k * 130, 245 + Y, 120, 70, fill='#F8CECC', stroke='#B85450', font=10)
d.box('prom', lab(('b', 'Prometheus :9090'), 'scrape 10 s · retención 15 d / 2 GB', 'recording rules: RED, negocio, pérdidas, FinOps'), 980, 390 + Y, 410, 100, fill='#F8CECC', stroke='#B85450')
d.box('node', lab(('b', 'node_exporter :9100'), 'network_mode: host (CPU, memoria, disco, red)'), 980, 570 + Y, 410, 70, fill='#F8CECC', stroke='#B85450')
d.edge('e_graf_prom', 'graf', 'prom', 'PromQL · HTTP 9090', color=BLUE, lx=-4, ly=0)
d.edge('e_prom_plat', 'prom', 'plat', 'scrape 10 s → targets :8081-8086', color=BLUE, dashed=1, exit=(0, 0.5), entry=(1, 0.5), ly=24, lx=10, extra='fontSize=9;')
d.edge('e_prom_hap', 'prom', 'haproxy', 'scrape :8404', color=BLUE, dashed=1, exit=(0, 0.2), entry=(1, 0.5), pts=[(880, 410 + Y), (880, 230 + Y)], lx=0, ly=-50)
d.edge('e_prom_node', 'prom', 'node', 'scrape host.docker.internal:9100', color=BLUE, dashed=1, lx=0, ly=0)

d.box('spof', lab(('b', 'Punto único de falla (SPOF)'), 'Contingencia, no alta disponibilidad. La alarma Pipeline-Logs vigila el heartbeat de /health.'), 960, 740 + Y, 450, 70, fill='#FFF2CC', stroke='#D6B656', font=10)

# ---- Servicios CloudWatch/SNS (fuera de la EC2), cadena vertical
CX = 1652
def item(i, res, y, cat, *lines):
    d.icon(i, res, CX, y, 56, cat=cat, label_pos='none')
    d.text(i + '_t', lab(*lines), CX + 66, y - 22, 285, 100, font=10, align='left', extra='verticalAlign=middle;')
item('mail', 'email', 95, 'integ', ('b', 'Correo del responsable'), 'suscripción email al tópico SNS')
item('sns', 'sns', 325, 'integ', ('b', 'Amazon SNS'), 'tópico andysmotors-alertas')
item('alm', 'alarm', 475, 'mgmt', ('b', 'Alarmas CloudWatch'), 'AndysMotors-Agenda-Silenciosa (principal)', 'CRM-Oportunidades-Huerfanas, Pagos-Fallidos, Pagos-Lentos, Pipeline-Logs, FinOps-Ingesta-Logs')
item('met', 'cloudwatch_2', 625, 'mgmt', ('b', 'Métricas personalizadas'), 'namespace AndysMotors', 'p. ej. AgendamientosDescartados')
item('mf', 'cloudwatch_2', 775, 'mgmt', ('b', 'Metric Filters (8)'), 'AgendamientosDescartados, OportunidadesSinCliente, PagosTotales, PagosFallidos, PagosLentos, ErroresAplicacion, LatenciaPagosMs, HeartbeatLogs')
item('logs', 'cloudwatch_logs', 925, 'mgmt', ('b', 'CloudWatch Logs'), 'log group /andysmotors/plataformas', 'retención 30 días')
item('dash', 'cloudwatch_2', 1075, 'mgmt', ('b', 'Dashboard unificado CloudWatch'), 'AndysMotors-EFT-Unificado', 'métricas, estado de alarmas y Logs Insights')

d.edge('e_agent_logs', 'agent', 'logs', 'HTTPS · PutLogEvents (logs del host)', color=PINK, exit=(1, 0.5), entry=(0, 0.5), ly=-14)
d.edge('e_logs_mf', 'logs', 'mf', 'evalúa patrón', color=PINK)
d.edge('e_mf_met', 'mf', 'met', 'value 1', color=PINK)
d.edge('e_met_alm', 'met', 'alm', 'Sum 60 s', color=PINK)
d.edge('e_alm_sns', 'alm', 'sns', 'AlarmActions', color=PINK)
d.edge('e_sns_mail', 'sns', 'mail', 'email', color=PINK)
d.edge('e_logs_dash', 'logs', 'dash', 'Logs Insights', color=PINK)

# ---- Leyenda tags FinOps
rows = [('Proyecto', 'AndysMotors-Observabilidad'), ('Entorno', 'Laboratorio | Desarrollo | Produccion'),
        ('Responsable', 'nombre.apellido'), ('CentroDeCostos', 'CC-TI-100'),
        ('Plataforma', 'web | stock | agenda | crm | pagos | gateway | multiple | observabilidad'),
        ('AccionCorrectiva', 'AC-1 … AC-7'), ('Name', 'andys-<rol> (solo EC2, EBS y SG)')]
tbl = '<b>Leyenda de tags FinOps (blueprint §7.1)</b><br><table style="font-size:11px;text-align:left;border-collapse:collapse" cellpadding="1">'
for k, v in rows:
    tbl += '<tr><td style="padding-right:14px"><b>%s</b></td><td>%s</td></tr>' % (html.escape(k), html.escape(v))
tbl += '</table>'
d.box('legend', tbl, 230, 1250, 1200, 190, fill='#F5F5F5', stroke='#999999', extra='align=left;spacingLeft=14;verticalAlign=middle;')
d.box('legend2', lab(('b', 'Leyenda de flechas'), 'Línea continua oscura: tráfico HTTP de usuarios', 'Línea discontinua azul: scrape de Prometheus (pull)', 'Línea azul continua: consulta PromQL de Grafana', 'Línea rosa: logs, métricas y alarmas hacia CloudWatch y SNS', 'Servicios de CloudWatch y SNS: fuera de la EC2'),
      1460, 1250, 550, 190, fill='#F5F5F5', stroke='#999999', extra='align=left;spacingLeft=14;verticalAlign=middle;')
d.save(OUT)
