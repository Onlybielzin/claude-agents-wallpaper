#!/usr/bin/env bash
# (Re)inicia o host do grafo nos monitores configurados em ~/.config/wpa/config.json.
#   monitors ausente  -> todos os monitores
#   monitors: []      -> desligado
#   monitors: [a,b]   -> só esses
set -uo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
CFG="${WPA_CONFIG:-$HOME/.config/wpa/config.json}"
PORT="${WPA_PORT:-8787}"
LAYER_LIB="$(ls /usr/lib/libgtk4-layer-shell.so* 2>/dev/null | head -1)"

STATE="$(python3 - "$CFG" <<'PY'
import json, sys
try:
    c = json.load(open(sys.argv[1]))
    if c.get("graphEnabled", True) is False:
        print("OFF")          # toggle mestre desligado
    else:
        m = c.get("monitors")
        if not isinstance(m, list):
            print("ALL")
        elif len(m) == 0:
            print("OFF")
        else:
            print(",".join(str(x) for x in m))
except FileNotFoundError:
    print("ALL")
except Exception:
    print("ALL")
PY
)"

# encerra o host atual (padrão com colchete pra não se auto-matar)
pkill -f "[w]allpaper_host.py" 2>/dev/null
sleep 0.4

if [[ "$STATE" == "OFF" ]]; then
  echo "[graph] desligado (nenhum monitor selecionado)"
  exit 0
fi

FPS="$(python3 - "$CFG" <<'PY'
import json, sys
try:
    c = json.load(open(sys.argv[1])); f = int(c.get("fps", 30))
    print(f if 1 <= f <= 144 else 30)
except Exception:
    print(30)
PY
)"

URL="file://$DIR/wallpaper/index.html?endpoint=http://127.0.0.1:$PORT/graph.json&fps=$FPS"
MON_ARG=""
[[ "$STATE" != "ALL" ]] && MON_ARG="$STATE"

setsid env LD_PRELOAD="$LAYER_LIB" \
  python3 -u "$DIR/host/wallpaper_host.py" --monitor "$MON_ARG" --url "$URL" \
  >/tmp/wpa-host.log 2>&1 &

echo "[graph] iniciado nos monitores: ${STATE}"
