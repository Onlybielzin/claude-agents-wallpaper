#!/usr/bin/env bash
# Abre o painel de controle. Sobe o backend se não estiver rodando e abre a janela.
set -uo pipefail
DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
PANEL_PORT="${WPA_PANEL_PORT:-8799}"

# backend
if ! curl -fsS "http://127.0.0.1:$PANEL_PORT/api/monitors" >/dev/null 2>&1; then
    setsid env WPA_PANEL_PORT="$PANEL_PORT" python3 "$DIR/panel/panel_server.py" \
        >/tmp/wpa-panel.log 2>&1 &
    for _ in $(seq 1 30); do
        curl -fsS "http://127.0.0.1:$PANEL_PORT/api/monitors" >/dev/null 2>&1 && break
        sleep 0.2
    done
fi

# janela (WebKit precisa rodar na sessão do usuário)
exec python3 "$DIR/host/panel_window.py" "http://127.0.0.1:$PANEL_PORT/"
