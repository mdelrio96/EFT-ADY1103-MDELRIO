cd C:/Users/Marcelo/Documents/Duoc/Semestre-6/Monitoreo/EFT/docs/diagramas
python _gen/gen_arquitectura.py arquitectura-andysmotors-tobe.drawio && python _gen/gen_flujo.py flujo-trazabilidad-aws.drawio
EDGE="/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
for f in flujo-trazabilidad-aws arquitectura-andysmotors-tobe; do timeout 150 "$EDGE" --headless=new --disable-gpu --user-data-dir="C:/Users/Marcelo/AppData/Local/Temp/edgeprof" --window-size=1600,1000 --virtual-time-budget=60000 --dump-dom "http://127.0.0.1:8765/render.html?file=$f.drawio&w=3000" 2>/dev/null | grep -o 'id="st">[^<]*<'; done
