#!/usr/bin/env bash
# Inicia o sistema do Claude Agents Wallpaper no login:
#   - coletor (lê ~/.claude/projects e serve o grafo)
#   - grafo nos monitores de ~/.config/wpa/config.json (camada bottom, transparente)
# O ciclo de imagens (wallpaper-cycle) continua por conta do Omarchy, atrás do grafo.
# O painel abre sob demanda pelo atalho SUPER+ALT+W.
set -uo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
export WPA_PORT="${WPA_PORT:-8787}"

# coletor (uma instância)
if ! curl -fsS "http://127.0.0.1:$WPA_PORT/graph.json" >/dev/null 2>&1; then
    setsid python3 "$DIR/collector/serve.py" >/tmp/wpa-collector.log 2>&1 &
    for _ in $(seq 1 25); do
        curl -fsS "http://127.0.0.1:$WPA_PORT/graph.json" >/dev/null 2>&1 && break
        sleep 0.2
    done
fi

# grafo nos monitores configurados
bash "$DIR/bin/graph-restart.sh"
