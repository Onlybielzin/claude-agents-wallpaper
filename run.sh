#!/usr/bin/env bash
# Sobe o coletor e o grafo nos monitores configurados (~/.config/wpa/config.json).
# O painel de controle abre sob demanda pelo atalho SUPER+ALT+W (ou: wpa-panel).
#
# Uso:
#   ./run.sh                 # coletor + grafo (monitores do config; padrão: todos)
#   WPA_PORT=9000 ./run.sh   # outra porta pro coletor
set -uo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
PORT="${WPA_PORT:-8787}"
export WPA_PORT="$PORT"

# 1) coletor (lê ~/.claude/projects e serve o grafo)
if ! curl -fsS "http://127.0.0.1:$PORT/graph.json" >/dev/null 2>&1; then
    echo "[wpa] iniciando coletor na porta $PORT"
    setsid python3 "$DIR/collector/serve.py" >/tmp/wpa-collector.log 2>&1 &
    for _ in $(seq 1 20); do
        curl -fsS "http://127.0.0.1:$PORT/graph.json" >/dev/null 2>&1 && break
        sleep 0.2
    done
fi

# 2) grafo nos monitores configurados
echo "[wpa] iniciando grafo (config-driven)"
bash "$DIR/bin/graph-restart.sh"

echo "[wpa] pronto. Painel: SUPER+ALT+W (ou rode: wpa-panel)"
