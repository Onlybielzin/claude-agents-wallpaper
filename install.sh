#!/usr/bin/env bash
# Instalador do Claude Agents Wallpaper.
#   - symlinks em ~/.local/bin (wpa-start, wpa-graph, wpa-cycle, wpa-panel)
#   - ícone do app no tema hicolor do usuário
#   - entrada .desktop (aparece no launcher)
#   - linhas de autostart no Hyprland (idempotente)
# Idempotente: pode rodar de novo sem duplicar nada.
set -euo pipefail

DIR="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor"
AUTO="$HOME/.config/hypr/autostart.conf"

echo "==> Claude Agents Wallpaper — instalando de $DIR"

# 0) checagem de dependências (avisa, não bloqueia)
miss=()
for cmd in python3 hyprctl gallery-dl; do command -v "$cmd" >/dev/null 2>&1 || miss+=("$cmd"); done
[ -e /usr/lib/libgtk4-layer-shell.so ] || miss+=("gtk4-layer-shell")
python3 -c "import gi; gi.require_version('WebKit','6.0')" 2>/dev/null || miss+=("webkitgtk-6.0")
if [ "${#miss[@]}" -gt 0 ]; then
  echo "!! dependências possivelmente faltando: ${miss[*]}"
  echo "   (Arch: sudo pacman -S python-gobject gtk4 gtk4-layer-shell webkitgtk-6.0 imagemagick)"
fi

# 1) symlinks dos executáveis
mkdir -p "$BIN"
chmod +x "$DIR"/bin/*.sh "$DIR"/run.sh 2>/dev/null || true
ln -sf "$DIR/bin/start.sh"         "$BIN/wpa-start"
ln -sf "$DIR/bin/graph-restart.sh" "$BIN/wpa-graph"
ln -sf "$DIR/bin/cycle.sh"         "$BIN/wpa-cycle"
ln -sf "$DIR/bin/open-panel.sh"    "$BIN/wpa-panel"
echo "==> symlinks em $BIN: wpa-start wpa-graph wpa-cycle wpa-panel"

# 2) ícone do app (tema hicolor do usuário)
for sz in 512 256 128 64 48 32; do
  src="$DIR/assets/icons/hicolor/${sz}x${sz}/apps/dev.wpa.panel.png"
  [ -f "$src" ] && { mkdir -p "$ICONS/${sz}x${sz}/apps"; cp -f "$src" "$ICONS/${sz}x${sz}/apps/"; }
done
gtk-update-icon-cache -f -t "$ICONS" 2>/dev/null || true
echo "==> ícone instalado (dev.wpa.panel)"

# 3) entrada .desktop (launcher), com Exec apontando pro symlink
mkdir -p "$APPS"
sed "s|^Exec=.*|Exec=$BIN/wpa-panel|" "$DIR/assets/dev.wpa.panel.desktop" > "$APPS/dev.wpa.panel.desktop"
update-desktop-database "$APPS" 2>/dev/null || true
echo "==> launcher instalado (busque 'Claude Agents Wallpaper')"

# 4) autostart no Hyprland (só adiciona se ainda não tiver)
if [ -f "$AUTO" ]; then
  if ! grep -q "wpa-start" "$AUTO"; then
    cat >> "$AUTO" <<EOF

# Claude Agents Wallpaper — ciclo de imagens + grafo de agentes
exec-once = $BIN/wpa-cycle
exec-once = $BIN/wpa-start
EOF
    echo "==> autostart adicionado em $AUTO"
  else
    echo "==> autostart já presente (ok)"
  fi
else
  echo "!! $AUTO não existe — adicione manualmente:"
  echo "     exec-once = $BIN/wpa-start"
fi

cat <<EOF

==> Pronto!
   - Abrir o painel agora:   wpa-panel
   - Subir grafo+coletor:    wpa-start   (ou ./run.sh)
   - Atalho sugerido (Hyprland, ~/.config/hypr/bindings.conf):
       bindd = SUPER ALT, W, Wallpaper panel, exec, wpa-panel
EOF
