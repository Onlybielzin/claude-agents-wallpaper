#!/usr/bin/env python3
"""
Host do wallpaper: ancora a página do grafo (wallpaper/index.html) numa superfície
wlr-layer-shell na camada BACKGROUND do Hyprland — igual o swaybg, atrás de todas as
janelas, sem roubar foco nem clique. Substitui o caminho web (CEF) quebrado do
linux-wallpaperengine, reaproveitando 100% da mesma página.

Uso:
  python3 wallpaper_host.py                  # todos os monitores
  python3 wallpaper_host.py --monitor DP-1   # só um output (por conector)
  WPA_URL=file:///.../index.html python3 wallpaper_host.py
"""
import os
import sys
import argparse

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gtk, WebKit, Gtk4LayerShell, Gdk, Gio, GLib  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_URL = "file://" + os.path.join(os.path.dirname(HERE), "wallpaper", "index.html")


class WallpaperApp(Gtk.Application):
    def __init__(self, url, monitor_filter):
        super().__init__(application_id="dev.wpa.claude_agents",
                         flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.url = url
        self.monitor_filter = monitor_filter
        self.windows = []
        self.first_web = None   # views "irmãs" compartilham 1 processo WebKit

    def do_activate(self):
        display = Gdk.Display.get_default()
        # janela GTK transparente: sem isso, o fundo (branco) do tema vaza por trás
        # do WebView e o scrim escuro vira um cinza lavado ("meio branco").
        css = Gtk.CssProvider()
        css.load_from_data(b"window, window.background { background: none; background-color: transparent; }")
        Gtk.StyleContext.add_provider_for_display(
            display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        monitors = display.get_monitors()
        n = monitors.get_n_items()
        made = 0
        for i in range(n):
            mon = monitors.get_item(i)
            conn = (mon.get_connector() or "")
            # monitor_filter: set de conectores; vazio/None = todos
            if self.monitor_filter and conn not in self.monitor_filter:
                continue
            self._make_surface(mon, conn)
            made += 1
        if made == 0:
            print(f"[host] nenhum monitor casou com filtro {self.monitor_filter!r}; "
                  f"conectores: {[monitors.get_item(i).get_connector() for i in range(n)]}")
            self.quit()
        else:
            print(f"[host] {made} superfície(s) de wallpaper criada(s)")
        # keep-alive: nudge LENTO (1/s) só pra o WebKit não "congelar" o render
        # de vez quando a superfície fica encoberta e não retoma. O RAF (limitado
        # a 30fps no JS) cuida da animação quando visível.
        GLib.timeout_add(1000, self._keepalive)
        # mantém o processo vivo
        self.hold()

    def _keepalive(self):
        for w in self.windows:
            w.queue_draw()
            child = w.get_child()
            if child is not None:
                child.queue_draw()
        return True  # repete

    def _make_surface(self, monitor, conn):
        win = Gtk.ApplicationWindow(application=self)

        # --- layer-shell: camada BOTTOM, fixo em todo o monitor ---
        # BOTTOM (nível 1) fica ACIMA do swaybg/wallpaper (nível 0/background) e
        # ABAIXO das janelas. Assim o trocador de wallpaper do Omarchy não cobre o grafo.
        Gtk4LayerShell.init_for_window(win)
        Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.BOTTOM)
        Gtk4LayerShell.set_monitor(win, monitor)
        Gtk4LayerShell.set_namespace(win, "wpa-claude-agents")
        for edge in (Gtk4LayerShell.Edge.TOP, Gtk4LayerShell.Edge.BOTTOM,
                     Gtk4LayerShell.Edge.LEFT, Gtk4LayerShell.Edge.RIGHT):
            Gtk4LayerShell.set_anchor(win, edge, True)
        # exclusive zone -1: ignora barras, cobre a tela toda
        Gtk4LayerShell.set_exclusive_zone(win, -1)

        # --- WebView transparente ---
        # related_view: monitores 2+ compartilham o MESMO processo WebKit do 1º
        # (1 processo de render em vez de N -> economiza ~150-200 MB por monitor).
        if self.first_web is not None:
            web = WebKit.WebView(related_view=self.first_web)
        else:
            web = WebKit.WebView()
            self.first_web = web

        transparent = Gdk.RGBA()
        transparent.red = transparent.green = transparent.blue = transparent.alpha = 0.0
        web.set_background_color(transparent)
        win.add_css_class("background")

        settings = web.get_settings()
        settings.set_enable_webgl(True)
        settings.set_enable_developer_extras(False)
        # desliga features pesadas que não usamos (economiza memória)
        for setter in ("set_enable_media", "set_enable_webaudio", "set_enable_media_stream",
                       "set_enable_back_forward_navigation_gestures"):
            try:
                getattr(settings, setter)(False)
            except Exception:
                pass
        settings.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        # permite fetch http://localhost a partir de file://
        try:
            settings.set_allow_file_access_from_file_urls(True)
            settings.set_allow_universal_access_from_file_urls(True)
        except Exception:
            pass

        web.load_uri(self.url)
        win.set_child(web)
        win.present()
        self.windows.append(win)
        print(f"[host] monitor {conn}: {self.url}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--monitor", default=None,
                    help="conector(es) do output, separados por vírgula (ex: DP-1,DP-3). vazio = todos")
    ap.add_argument("--url", default=os.environ.get("WPA_URL", DEFAULT_URL))
    args = ap.parse_args()

    mon_filter = None
    if args.monitor:
        mon_filter = set(m.strip() for m in args.monitor.split(",") if m.strip())

    app = WallpaperApp(args.url, mon_filter)
    try:
        app.run(None)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
