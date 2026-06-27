#!/usr/bin/env bash
# Inicia o ciclo de wallpaper do Omarchy com o intervalo configurado em
# ~/.config/wpa/config.json (cycleSeconds, padrão 300s). O wallpaper-cycle já
# mata a instância anterior (PIDFILE), então rodar de novo troca o intervalo.
CFG="${WPA_CONFIG:-$HOME/.config/wpa/config.json}"

SECS="$(python3 - "$CFG" <<'PY'
import json, sys
try:
    c = json.load(open(sys.argv[1]))
    s = int(c.get("cycleSeconds", 300))
    print(s if s >= 10 else 300)
except Exception:
    print(300)
PY
)"

exec wallpaper-cycle "$SECS"
