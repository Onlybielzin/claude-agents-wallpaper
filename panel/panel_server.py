#!/usr/bin/env python3
"""
Backend do painel de controle do Claude Agents Wallpaper.

Abas:
  - Wallpaper: você digita uma vibe -> a IA (claude -p) vira uma query de busca ->
    gallery-dl baixa candidatos (paisagem + boa resolução) pra um staging ->
    você escolhe no grid -> as escolhidas entram no ciclo do Omarchy.
  - Config: escolhe em quais monitores o grafo de agentes aparece.

Servido em http://127.0.0.1:8799/ (a janela do painel carrega isso direto via http,
então é same-origin — sem dor de CORS).
"""
import json
import os
import re
import shutil
import hashlib
import subprocess
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PORT = int(os.environ.get("WPA_PANEL_PORT", "8799"))
CONFIG = os.environ.get("WPA_CONFIG", os.path.join(HOME, ".config", "wpa", "config.json"))
STAGING = os.path.join(HOME, ".cache", "wpa", "staging")
GALLERYDL = os.path.join(HOME, ".local", "bin", "gallery-dl")
GRAPH_RESTART = os.path.join(ROOT, "bin", "graph-restart.sh")
MINW = 1280

# ---------------- config ----------------

def load_config():
    try:
        with open(CONFIG) as f:
            return json.load(f)
    except Exception:
        return {}

def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG, "w") as f:
        json.dump(cfg, f, indent=2)

def list_monitors():
    try:
        out = subprocess.check_output(["hyprctl", "monitors", "-j"], text=True)
        mons = json.loads(out)
        return [{"name": m["name"], "w": m["width"], "h": m["height"]} for m in mons]
    except Exception:
        return []

# ---------------- wallpaper ----------------

def current_theme():
    try:
        with open(os.path.join(HOME, ".config/omarchy/current/theme.name")) as f:
            return f.read().strip() or "default"
    except Exception:
        return "default"

def backgrounds_dir():
    return os.path.join(HOME, ".config/omarchy/backgrounds", current_theme())

def ai_expand(vibe):
    """Usa o próprio agente (claude -p) pra virar a vibe numa query de busca em inglês."""
    vibe = (vibe or "").strip()
    if not vibe:
        return ""
    prompt = (
        "Você é um curador de wallpapers. O usuário descreveu esta vibe: "
        f"\"{vibe}\". Responda APENAS com uma query de busca em inglês (3 a 6 palavras) "
        "para o Pinterest que traga wallpapers de PAISAGEM lindos pra essa vibe. "
        "Sem aspas, sem explicação, só a query."
    )
    try:
        out = subprocess.run(
            ["claude", "-p", prompt],
            capture_output=True, text=True, timeout=90,
        ).stdout.strip()
        # pega a primeira linha não-vazia, limpa
        line = next((l.strip() for l in out.splitlines() if l.strip()), "")
        line = re.sub(r'^["\'`]+|["\'`]+$', "", line)
        return line[:80] or vibe
    except Exception:
        return vibe  # fallback: busca literal

def img_size(path):
    try:
        out = subprocess.check_output(["identify", "-format", "%w %h", path],
                                      text=True, stderr=subprocess.DEVNULL)
        w, h = out.split()[:2]
        return int(w), int(h)
    except Exception:
        return 0, 0

def search(vibe, count):
    """Busca literal no Pinterest, baixa candidatos pro staging e devolve a lista."""
    term = (vibe or "").strip()
    # limpa staging anterior
    shutil.rmtree(STAGING, ignore_errors=True)
    os.makedirs(STAGING, exist_ok=True)

    # baixa bem mais que o pedido — o filtro de paisagem descarta muita coisa
    fetch = max(count * 8, 60)
    enc = urllib.parse.quote(term)
    url = f"https://www.pinterest.com/search/pins/?q={enc}"
    tmp = os.path.join(STAGING, "_raw")
    os.makedirs(tmp, exist_ok=True)
    try:
        subprocess.run(
            [GALLERYDL, "--range", f"1-{fetch}", "-d", tmp,
             "--filter", "extension in ('jpg','jpeg','png','webp')", url],
            capture_output=True, text=True, timeout=180,
        )
    except Exception:
        pass

    # filtra paisagem + resolução + dedup, copia pro staging com id=md5
    items = []
    seen = set()
    # hashes já no ciclo (pra marcar duplicados)
    in_cycle = set()
    bg = backgrounds_dir()
    if os.path.isdir(bg):
        for fn in os.listdir(bg):
            m = re.search(r"pin-([0-9a-f]{32})", fn)
            if m:
                in_cycle.add(m.group(1))

    for root, _, files in os.walk(tmp):
        for fn in files:
            if len(items) >= count:
                break
            p = os.path.join(root, fn)
            ext = fn.rsplit(".", 1)[-1].lower()
            if ext not in ("jpg", "jpeg", "png", "webp"):
                continue
            w, h = img_size(p)
            if not (w >= MINW and w >= h):
                continue
            with open(p, "rb") as f:
                digest = hashlib.md5(f.read()).hexdigest()
            if digest in seen:
                continue
            seen.add(digest)
            dest = os.path.join(STAGING, f"{digest}.{ext}")
            shutil.copy(p, dest)
            items.append({"id": digest, "ext": ext, "w": w, "h": h,
                          "in_cycle": digest in in_cycle})
    shutil.rmtree(tmp, ignore_errors=True)
    return {"term": term, "items": items}

def staged_path(img_id):
    for ext in ("jpg", "jpeg", "png", "webp"):
        p = os.path.join(STAGING, f"{img_id}.{ext}")
        if os.path.exists(p):
            return p
    return None

def add_to_cycle(ids):
    bg = backgrounds_dir()
    os.makedirs(bg, exist_ok=True)
    added = 0
    for img_id in ids:
        if not re.fullmatch(r"[0-9a-f]{32}", img_id or ""):
            continue
        src = staged_path(img_id)
        if not src:
            continue
        ext = src.rsplit(".", 1)[-1]
        dest = os.path.join(bg, f"pin-{img_id}.{ext}")
        if not os.path.exists(dest):
            shutil.copy(src, dest)
            added += 1
    total = len([f for f in os.listdir(bg)]) if os.path.isdir(bg) else 0
    return {"added": added, "total": total}

# ---------------- galeria (wallpapers já no ciclo) ----------------

IMG_EXT = ("jpg", "jpeg", "png", "webp")

def list_cycle():
    """Lista os wallpapers atualmente na pasta do tema (o que cicla)."""
    bg = backgrounds_dir()
    items = []
    if os.path.isdir(bg):
        for fn in sorted(os.listdir(bg)):
            p = os.path.join(bg, fn)
            if os.path.isfile(p) and fn.rsplit(".", 1)[-1].lower() in IMG_EXT:
                items.append({"file": fn})
    return {"theme": current_theme(), "dir": bg, "items": items}

def cycle_file(name):
    """Caminho seguro de um arquivo dentro da pasta do tema (sem path traversal)."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    bg = backgrounds_dir()
    p = os.path.join(bg, name)
    if os.path.isfile(p) and os.path.dirname(os.path.realpath(p)) == os.path.realpath(bg):
        return p
    return None

def remove_from_cycle(files):
    removed = 0
    for fn in files or []:
        p = cycle_file(fn)
        if p:
            try:
                os.remove(p)
                removed += 1
            except OSError:
                pass
    bg = backgrounds_dir()
    total = len([f for f in os.listdir(bg)]) if os.path.isdir(bg) else 0
    return {"removed": removed, "total": total}

# ---------------- http ----------------

class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _static(self, name, ctype):
        try:
            with open(os.path.join(HERE, name), "rb") as f:
                self._send(200, f.read(), ctype)
        except Exception:
            self._send(404, b"not found", "text/plain")

    def _body_json(self):
        n = int(self.headers.get("Content-Length", 0))
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode())
        except Exception:
            return {}

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._static("panel.html", "text/html; charset=utf-8")
        if path == "/panel.js":
            return self._static("panel.js", "application/javascript")
        if path == "/panel.css":
            return self._static("panel.css", "text/css")
        if path == "/icon.png":
            try:
                with open(os.path.join(ROOT, "assets", "icon.png"), "rb") as f:
                    return self._send(200, f.read(), "image/png")
            except Exception:
                return self._send(404, b"no", "text/plain")
        if path == "/api/monitors":
            cfg = load_config()
            mons = list_monitors()
            enabled = cfg.get("monitors")
            if not isinstance(enabled, list):
                enabled = [m["name"] for m in mons]  # padrão: todos
            return self._send(200, {"monitors": mons, "enabled": enabled,
                                    "graphEnabled": cfg.get("graphEnabled", True),
                                    "cycleSeconds": int(cfg.get("cycleSeconds", 300)),
                                    "fps": int(cfg.get("fps", 30))})
        if path.startswith("/api/thumb/"):
            img_id = path.rsplit("/", 1)[-1]
            p = staged_path(img_id)
            if p:
                ct = "image/png" if p.endswith("png") else "image/jpeg"
                with open(p, "rb") as f:
                    return self._send(200, f.read(), ct)
            return self._send(404, b"no", "text/plain")
        if path == "/api/cycle":
            return self._send(200, list_cycle())
        if path == "/api/cyclethumb":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            p = cycle_file((q.get("f") or [""])[0])
            if p:
                ct = "image/png" if p.endswith("png") else "image/jpeg"
                with open(p, "rb") as f:
                    return self._send(200, f.read(), ct)
            return self._send(404, b"no", "text/plain")
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        data = self._body_json()
        if path == "/api/monitors":
            cfg = load_config()
            cfg["monitors"] = [str(m) for m in data.get("enabled", [])]
            if "graphEnabled" in data:
                cfg["graphEnabled"] = bool(data.get("graphEnabled"))
            if "fps" in data:
                try:
                    f = int(data.get("fps"))
                    if 1 <= f <= 144:
                        cfg["fps"] = f
                except (TypeError, ValueError):
                    pass
            cycle_changed = False
            if "cycleSeconds" in data:
                try:
                    s = int(data.get("cycleSeconds"))
                    if s >= 10:
                        cycle_changed = (s != int(cfg.get("cycleSeconds", 300)))
                        cfg["cycleSeconds"] = s
                except (TypeError, ValueError):
                    pass
            save_config(cfg)
            try:
                subprocess.Popen(["bash", GRAPH_RESTART])
            except Exception:
                pass
            if cycle_changed:
                try:
                    subprocess.Popen(["setsid", "bash",
                                      os.path.join(ROOT, "bin", "cycle.sh")])
                except Exception:
                    pass
            return self._send(200, {"ok": True, "enabled": cfg["monitors"]})
        if path == "/api/search":
            res = search(data.get("vibe", ""), int(data.get("count", 12)))
            return self._send(200, res)
        if path == "/api/add":
            return self._send(200, add_to_cycle(data.get("ids", [])))
        if path == "/api/remove":
            return self._send(200, remove_from_cycle(data.get("files", [])))
        return self._send(404, {"error": "not found"})

    def log_message(self, *a):
        pass


def main():
    os.makedirs(STAGING, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"[painel] http://127.0.0.1:{PORT}/")
    srv.serve_forever()


if __name__ == "__main__":
    main()
