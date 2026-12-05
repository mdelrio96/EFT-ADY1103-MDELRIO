import sys, html
sys.path.insert(0, __file__.rsplit('\\', 1)[0])
from lib import *

OUT = sys.argv[1]
d = D(2540, 830)
PINK = '#E7157B'; BLUE = '#147EBA'; RED = '#C00000'; DK = '#232F3E'
PITCH = 280; W = 190; X0 = 40
cx = lambda i: X0 + i * PITCH

d.text('tt1', lab(('b', 'Flujo de trazabilidad de una falla · agenda_silenciosa (INC-2026-1114)')), 40, 8, 2400, 34, font=22, align='left')
d.text('t2', 'De simular_incidente.py al correo (CloudWatch) y, en paralelo, al panel rojo de Grafana (Prometheus). Región us-east-1.', 40, 44, 2400, 24, font=13, align='left', color='#555555')

# carriles
d.box('lane1', lab(('b', 'Rama CloudWatch · log → métrica → alarma → correo')), 20, 80, 2500, 260, fill='#FFF5FA', stroke=PINK, dashed=1, rounded=0, top=True, font=12, extra='align=left;spacingLeft=10;')
d.box('lane2', lab(('b', 'Rama Prometheus · métricas en tiempo real')), 20, 360, 2500, 240, fill='#F4F9FD', stroke=BLUE, dashed=1, rounded=0, top=True, font=12, extra='align=left;spacingLeft=10;')
d.box('lane3', lab(('b', 'Medición del MTTD')), 20, 620, 2500, 180, fill='#FFFBF0', stroke='#D6B656', dashed=1, rounded=0, top=True, font=12, extra='align=left;spacingLeft=10;')

def node(i, col, y, res, cat, stroke, num, *lines, h=190, fill='#ffffff'):
    x = cx(col)
    d.box(i, lab(*lines), x, y, W, h, fill=fill, stroke=stroke, font=11, extra='verticalAlign=top;spacingTop=72;spacingLeft=4;spacingRight=4;')
    d.icon(i + '_i', res, x + (W - 52) // 2, y + 12, 52, cat=cat, label_pos='none')
    if num:
        d.add(i + '_n', str(num), 'ellipse;whiteSpace=wrap;html=1;fillColor=%s;strokeColor=none;fontColor=#ffffff;fontStyle=1;fontSize=12;' % stroke, x + 8, y + 8, 26, 26)

Y1 = 135
node('n1', 0, Y1, 'command_line_interface', 'gen', DK, 1, ('b', 'simular_incidente.py'), "inyecta el escenario 'agenda_silenciosa'", 'registra la bitácora: escenario,ON con hora_real_utc')
node('n2', 1, Y1, 'ec2', 'compute', ORG := '#D86613', 2, ('b', 'Plataforma agenda'), 'agenda-api:8083', "escribe en el log: 'agendamiento descartado sin persistir'")
node('n3', 2, Y1, 'cloudwatch_2', 'mgmt', PINK, 3, ('b', 'CloudWatch Agent'), 'lee /var/log/andysmotors/agenda.log', 'flush cada 5 s')
node('n4', 3, Y1, 'cloudwatch_logs', 'mgmt', PINK, 4, ('b', 'CloudWatch Logs'), 'log group /andysmotors/plataformas', 'log stream agenda')
node('n5', 4, Y1, 'cloudwatch_2', 'mgmt', PINK, 5, ('b', 'Metric Filter'), 'AgendamientosDescartados', '{ $.mensaje = "agendamiento descartado sin persistir" }', 'value 1 · default 0 · Count')
node('n6', 5, Y1, 'cloudwatch_2', 'mgmt', PINK, 6, ('b', 'Métrica personalizada'), 'namespace AndysMotors', 'AgendamientosDescartados', 'Sum por período')
node('n7', 6, Y1, 'alarm', 'mgmt', RED, 7, ('b', 'Alarma CloudWatch'), 'AndysMotors-Agenda-Silenciosa', 'Sum · period 60 s · 1 de 1 evaluaciones · umbral >= 1', ('r', 'estado OK → ALARM'), fill='#FFF0F0')
node('n8', 7, Y1, 'sns', 'integ', PINK, 8, ('b', 'Amazon SNS'), 'tópico andysmotors-alertas', 'AlarmActions y OKActions')
node('n9', 8, Y1, 'email', 'integ', PINK, 9, ('b', 'Correo del responsable'), 'notificación de la alarma')

labs = ['activa falla', 'log JSON', 'eventos', 'patrón', 'value 1', 'Sum 60 s', 'AlarmActions', 'email']
for k in range(8):
    d.edge('e%d' % (k + 1), 'n%d' % (k + 1), 'n%d' % (k + 2), labs[k], color=PINK if k else DK, font=9)

# Rama Prometheus
Y2 = 395
node('p1', 1, Y2, 'ec2', 'compute', ORG, None, ('b', 'agenda-api:8083 /metrics'), 'agendamientos_solicitados_total', 'agendamientos_confirmados_total', h=170)
node('p2', 2, Y2, 'container_2', 'compute', '#B85450', None, ('b', 'Prometheus :9090'), 'scrape cada 10 s', 'evaluation_interval 10 s', h=170)
node('p3', 3, Y2, 'container_2', 'compute', '#B85450', None, ('b', 'Recording rule'), 'negocio:agenda_exito:ratio_rate1m', 'confirmados / solicitados', 'detección: < 0.98', h=170)
node('p4', 4, Y2, 'container_2', 'compute', '#B85450', None, ('b', 'Grafana :3000 · Negocio'), '¿Se guardan las visitas que agendan los clientes? (%)', ('r', 'panel en rojo: éxito 0 %'), h=170, fill='#FFF0F0')
d.edge('ep0', 'n2', 'p1', 'expone /metrics', color=BLUE, extra='', lx=0, ly=0)
d.edge('ep1', 'p1', 'p2', 'scrape HTTP', color=BLUE, dashed=1, font=9)
d.edge('ep2', 'p2', 'p3', 'evalúa regla', color=BLUE, font=9)
d.edge('ep3', 'p3', 'p4', 'PromQL', color=BLUE, font=9)

d.box('noteprom', lab(('b', 'MTTD Prometheus'), 'primer instante en que negocio:agenda_exito:ratio_rate1m < 0.98 (query_range, step 5 s) menos T0 → mttd_prom_s'),
      cx(4) + 190 + 40, Y2, 340, 100, fill='#ffffff', stroke=BLUE, font=10, dashed=1)
d.box('noteutc', lab(('b', 'Zona horaria'), 'La EC2 usa UTC. El MTTD se mide con hora_real_utc, no con hora_real_local.', 'La hora del correo SNS se toma de su cabecera, a mano.'),
      1880, Y2, 590, 100, fill='#ffffff', stroke='#D6B656', font=10, dashed=1)

# MTTD
d.box('tt0', lab(('b', 'T0 · hora_real_utc de la bitácora'), "fila escenario,ON de 'agenda_silenciosa'"), 40, 665, 330, 70, fill='#ffffff', stroke=DK, font=11)
d.box('tt1', lab(('b', 'T1 · transición a ALARM'), 'primer StateUpdate OK → ALARM (describe-alarm-history)'), 1625, 665, 380, 70, fill='#FFF0F0', stroke=RED, font=11)
d.edge('m0', 'n1', 'tt0', entry=(0.288, 0), '', color=DK, dashed=1, width=1)
d.edge('m1', 'n7', 'tt1', '', color=RED, dashed=1, width=1)
d.edge('mttd', 'tt0', 'tt1', 'MTTD (CloudWatch) = T1 − T0 · scripts/medir_mttd.py → mttd_cw_s', color=RED, both=True, width=3, font=12, ly=-14)
d.save(OUT)
