#!/usr/bin/env python3
"""Janela flutuante do painel (GTK4 + WebKit) carregando o backend local."""
import os
import sys
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gtk, WebKit, Gio  # noqa: E402

URL = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("WPA_PANEL_URL", "http://127.0.0.1:8799/")


class Panel(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.wpa.panel",
                         flags=Gio.ApplicationFlags.NON_UNIQUE)

    def do_activate(self):
        win = Gtk.ApplicationWindow(application=self)
        win.set_title("Claude Agents Wallpaper")
        win.set_default_size(1120, 740)
        web = WebKit.WebView()
        web.get_settings().set_enable_developer_extras(True)
        web.load_uri(URL)
        win.set_child(web)
        win.present()


Panel().run(None)
