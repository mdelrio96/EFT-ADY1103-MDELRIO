import html
from xml.sax.saxutils import quoteattr


def lab(*lines):
    """Cada linea: str o ('b', str) para negrita o ('s', str, size) para tamaño."""
    out = []
    for l in lines:
        if isinstance(l, tuple):
            if l[0] == 'b':
                out.append('<b>%s</b>' % html.escape(l[1], quote=False))
            elif l[0] == 's':
                out.append('<font style="font-size:%dpx">%s</font>' % (l[2], html.escape(l[1], quote=False)))
            elif l[0] == 'r':
                out.append('<font color="#C00000"><b>%s</b></font>' % html.escape(l[1], quote=False))
        else:
            out.append(html.escape(l, quote=False))
    return '<br>'.join(out)


COL = {  # categoria -> color de icono aws4
    'compute': '#ED7100', 'mgmt': '#E7157B', 'users': '#232F3E', 'integ': '#E7157B', 'gen': '#232F3E',
}


class D:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.cells = []
        self.n = 1

    def _id(self, i):
        if i: return i
        self.n += 1
        return 'c%d' % self.n

    def add(self, i, value, style, x, y, w, h, parent='1', vertex=True):
        i = self._id(i)
        self.cells.append('<mxCell id=%s value=%s style=%s parent=%s vertex="1"><mxGeometry x="%s" y="%s" width="%s" height="%s" as="geometry"/></mxCell>'
                          % (quoteattr(i), quoteattr(value), quoteattr(style), quoteattr(parent), x, y, w, h))
        return i

    def box(self, i, value, x, y, w, h, fill='#ffffff', stroke='#232F3E', extra='', font=11, parent='1', dashed=0, rounded=1, top=False):
        st = ('rounded=%d;arcSize=6;whiteSpace=wrap;html=1;fillColor=%s;strokeColor=%s;fontSize=%d;fontColor=#232F3E;dashed=%d;%s'
              % (rounded, fill, stroke, font, dashed, 'verticalAlign=top;' if top else ''))
        return self.add(i, value, st + extra, x, y, w, h, parent)

    def text(self, i, value, x, y, w, h, font=12, align='center', extra='', color='#232F3E'):
        st = 'text;html=1;whiteSpace=wrap;align=%s;verticalAlign=middle;fontSize=%d;fontColor=%s;%s' % (align, font, color, extra)
        return self.add(i, value, st, x, y, w, h)

    def icon(self, i, res, x, y, size=48, cat='mgmt', value='', label_pos='below', font=11, w=None):
        base = 'sketch=0;outlineConnect=0;fontColor=#232F3E;fillColor=%s;strokeColor=#ffffff;dashed=0;html=1;fontSize=%d;aspect=fixed;shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.%s;' % (COL[cat], font, res)
        if label_pos == 'below':
            base += 'verticalLabelPosition=bottom;verticalAlign=top;align=center;'
        elif label_pos == 'right':
            base += 'labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;spacingLeft=6;whiteSpace=wrap;'
        elif label_pos == 'none':
            base += 'labelPosition=center;'
        return self.add(i, value, base, x, y, size, size)

    def group(self, i, value, x, y, w, h, gr=None, stroke='#232F3E', fill='none', dashed=0, font=12, extra=''):
        if gr:
            st = 'shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.%s;strokeColor=%s;fillColor=%s;verticalAlign=top;align=left;spacingLeft=34;fontColor=%s;dashed=%d;html=1;fontSize=%d;fontStyle=1;whiteSpace=wrap;container=0;' % (gr, stroke, fill, stroke, dashed, font)
        else:
            st = 'rounded=0;whiteSpace=wrap;html=1;fillColor=%s;strokeColor=%s;dashed=%d;verticalAlign=top;align=left;spacingLeft=8;fontColor=%s;fontSize=%d;fontStyle=1;' % (fill, stroke, dashed, stroke, font)
        return self.add(i, value, st + extra, x, y, w, h)

    def edge(self, i, src, tgt, value='', color='#232F3E', dashed=0, pts=None, exit=None, entry=None, both=False, width=2, font=10, extra='', lx=None, ly=None):
        i = self._id(i)
        st = ('edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;endFill=1;strokeWidth=%d;strokeColor=%s;fontSize=%d;fontColor=%s;labelBackgroundColor=#ffffff;dashed=%d;'
              % (width, color, font, color if color != '#232F3E' else '#232F3E', dashed))
        if both: st += 'startArrow=block;startFill=1;'
        if exit: st += 'exitX=%s;exitY=%s;exitDx=0;exitDy=0;' % exit
        if entry: st += 'entryX=%s;entryY=%s;entryDx=0;entryDy=0;' % entry
        st += extra
        geo = '<mxGeometry relative="1" as="geometry">'
        if lx is not None or ly is not None:
            geo += '<mxPoint x="%s" y="%s" as="offset"/>' % (lx or 0, ly or 0)
        if pts:
            geo += '<Array as="points">' + ''.join('<mxPoint x="%s" y="%s"/>' % p for p in pts) + '</Array>'
        geo += '</mxGeometry>'
        self.cells.append('<mxCell id=%s value=%s style=%s parent="1" source=%s target=%s edge="1">%s</mxCell>'
                          % (quoteattr(i), quoteattr(value), quoteattr(st), quoteattr(src), quoteattr(tgt), geo))

    def save(self, path):
        xml = ('<mxfile host="app.diagrams.net"><diagram name="Pagina-1" id="p1"><mxGraphModel dx="1400" dy="900" grid="0" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>%s</root></mxGraphModel></diagram></mxfile>'
               % (self.w, self.h, ''.join(self.cells)))
        open(path, 'w', encoding='utf-8').write(xml)
