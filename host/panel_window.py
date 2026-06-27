#!/usr/bin/env python3
"""Janela flutuante do painel (GTK4 + WebKit) carregando o backend local."""
import os
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gtk, WebKit, Gio, GLib, Gdk  # noqa: E402

# app_id no Wayland = nome do programa -> casa com dev.wpa.panel.desktop e com o
# ícone instalado em hicolor/.../apps/dev.wpa.panel.png (taskbar/launcher usam isso).
APP_ID = "dev.wpa.panel"
GLib.set_prgname(APP_ID)

URL = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("WPA_PANEL_URL", "http://127.0.0.1:8799/")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Panel(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.NON_UNIQUE)

    def do_activate(self):
        # garante que o tema de ícones ache o nosso (mesmo sem instalar no sistema)
        try:
            theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
            theme.add_search_path(os.path.join(os.path.expanduser("~"), ".local/share/icons"))
            theme.add_search_path(os.path.join(ROOT, "assets", "icons"))
        except Exception:
            pass

        win = Gtk.ApplicationWindow(application=self)
        win.set_title("Claude Agents Wallpaper")
        win.set_default_size(1120, 740)
        # ícone da janela (barra/título) — best-effort entre versões do GTK4
        for fn in ("set_icon_name",):
            try:
                getattr(win, fn)(APP_ID)
            except Exception:
                pass
        web = WebKit.WebView()
        web.get_settings().set_enable_developer_extras(True)
        web.load_uri(URL)
        win.set_child(web)
        win.present()


Panel().run(None)
