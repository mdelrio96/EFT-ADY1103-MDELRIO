# Se ubica en la carpeta de diagramas (relativa a este script, sin rutas de usuario).
cd "$(dirname "$0")/.."
# Genera los dos .drawio desde los scripts Python.
python _gen/gen_arquitectura.py arquitectura-andysmotors-tobe.drawio && python _gen/gen_flujo.py flujo-trazabilidad-aws.drawio
# Ruta de Edge en Windows; se puede sobrescribir con la variable EDGE.
EDGE="${EDGE:-/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe}"
# Renderiza cada diagrama con Edge headless contra render_server.py (puerto 8765) y muestra el estado de exportación.
for f in flujo-trazabilidad-aws arquitectura-andysmotors-tobe; do timeout 150 "$EDGE" --headless=new --disable-gpu --user-data-dir="${TMPDIR:-/tmp}/edgeprof" --window-size=1600,1000 --virtual-time-budget=60000 --dump-dom "http://127.0.0.1:8765/render.html?file=$f.drawio&w=3000" 2>/dev/null | grep -o 'id="st">[^<]*<'; done
