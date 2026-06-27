#!/usr/bin/env python3
"""
Coletor + servidor do grafo de agentes do Claude Code.

Varre ~/.claude/projects/** e monta um grafo:
  - nó "session"   por cada sessão (arquivo <id>.jsonl)
  - nó "subagent"  por cada subagente (subagents/agent-*.jsonl)
  - nó "workflow"  agrupando agentes de workflow (subagents/workflows/wf_*/)

Um nó está "thinking" (pulsando) se o arquivo foi modificado há < ACTIVE_WINDOW s.
Só inclui sessões/agentes tocados nas últimas RECENT_WINDOW s (pra não poluir).

Serve em http://127.0.0.1:PORT/graph.json com CORS liberado, pra o web wallpaper
(rodando em file:// dentro do CEF do linux-wallpaperengine) conseguir fazer fetch.
"""
import json
import os
import time
import glob
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
PROJECTS_DIR = os.path.join(HOME, ".claude", "projects")

PORT = int(os.environ.get("WPA_PORT", "8787"))
ACTIVE_WINDOW = float(os.environ.get("WPA_ACTIVE", "4"))       # "pensando agora"
AGENT_WINDOW = float(os.environ.get("WPA_AGENT", "90"))        # subagente some N s após a última escrita
#   12s era curto demais: o agente sumia entre tool calls. 90s mantém ele visível
#   enquanto trabalha e ainda fecha ~1,5min após terminar de vez.
RECENT_WINDOW = float(os.environ.get("WPA_RECENT", "1200"))    # incluir sessão no grafo (20 min)
CACHE_TTL = 0.4                                                # rescan no máx ~2x/s

_cache = {"ts": 0.0, "data": None}


def session_hue(sid):
    """Matiz (0-360) estável e bem distribuída por sessão (ângulo áureo)."""
    h = int(hashlib.md5(sid.encode("utf-8")).hexdigest()[:8], 16)
    return round((h * 0.61803398875) % 1.0 * 360, 1)


def _read_session_meta(jsonl_path):
    """Extrai título (aiTitle) e cwd da sessão sem ler o arquivo inteiro."""
    title = None
    cwd = None
    try:
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                if i > 400:  # título costuma aparecer cedo; não varrer sessões gigantes
                    break
                line = line.strip()
                if not line:
                    continue
                # busca barata antes de parsear JSON
                if '"aiTitle"' not in line and '"cwd"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if not title and d.get("aiTitle"):
                    title = d["aiTitle"]
                if not cwd and d.get("cwd"):
                    cwd = d["cwd"]
                if title and cwd:
                    break
    except Exception:
        pass
    return title, cwd


def _read_agent_meta(meta_path):
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d.get("agentType"), d.get("description")
    except Exception:
        return None, None


def build_graph():
    now = time.time()
    nodes = []
    links = []
    seen = set()

    def add_node(node):
        if node["id"] in seen:
            return
        seen.add(node["id"])
        nodes.append(node)

    if not os.path.isdir(PROJECTS_DIR):
        return {"ts": now, "nodes": [], "links": []}

    WT_MARK = "--claude-worktrees-"
    # principal de cada projeto (sessão mais recente do projeto-pai, não-worktree)
    project_principal = {}      # proj_name -> {"id":sess_id, "mtime":mtime}
    worktree_links = []         # [(parent_project, wt_sess_id)]

    for proj in os.scandir(PROJECTS_DIR):
        if not proj.is_dir():
            continue
        proj_name = proj.name

        # sessões = arquivos *.jsonl no topo do projeto
        for jsonl in glob.glob(os.path.join(proj.path, "*.jsonl")):
            sid = os.path.splitext(os.path.basename(jsonl))[0]
            try:
                mtime = os.path.getmtime(jsonl)
            except OSError:
                continue
            age = now - mtime
            session_dir = os.path.join(proj.path, sid)

            # idade do nó = arquivo mais recente entre a sessão e seus subagentes
            newest = mtime

            # --- subagentes diretos ---
            sub_glob = os.path.join(session_dir, "subagents", "agent-*.jsonl")
            sub_files = glob.glob(sub_glob)
            # --- subagentes de workflow ---
            wf_glob = os.path.join(session_dir, "subagents", "workflows", "wf_*", "agent-*.jsonl")
            wf_files = glob.glob(wf_glob)

            for sf in sub_files + wf_files:
                try:
                    smt = os.path.getmtime(sf)
                except OSError:
                    continue
                if smt > newest:
                    newest = smt

            # filtra: só sessões recentes (ou com subagente recente)
            if (now - newest) > RECENT_WINDOW:
                continue

            title, cwd = _read_session_meta(jsonl)
            label = title or (os.path.basename(cwd) if cwd else proj_name.replace("-home-vings", "~"))

            hue = session_hue(sid)
            sess_id = "sess:" + sid

            is_worktree = WT_MARK in proj_name
            if is_worktree:
                parent_project = proj_name.split(WT_MARK, 1)[0]
                wtname = proj_name.split(WT_MARK, 1)[1]
                worktree_links.append((parent_project, sess_id))
            else:
                parent_project = None
                wtname = ""
                # registra a sessão principal do projeto (a mais recente)
                cur = project_principal.get(proj_name)
                if cur is None or mtime > cur["mtime"]:
                    project_principal[proj_name] = {"id": sess_id, "mtime": mtime}

            add_node({
                "id": sess_id,
                "label": label[:48],
                "kind": "session",
                "active": age < ACTIVE_WINDOW,
                "age": round(age, 1),
                "cwd": cwd or "",
                "hue": hue,
                "worktree": is_worktree,
                "wtname": wtname,
            })

            # nós de subagente diretos — só aparecem enquanto vivos (fecham ao terminar)
            for sf in sub_files:
                try:
                    smt = os.path.getmtime(sf)
                except OSError:
                    continue
                if (now - smt) > AGENT_WINDOW:
                    continue  # terminou -> fecha
                aid = os.path.basename(sf)[len("agent-"):-len(".jsonl")]
                meta_path = sf[:-len(".jsonl")] + ".meta.json"
                atype, desc = _read_agent_meta(meta_path)
                nid = "agent:" + aid
                add_node({
                    "id": nid,
                    "label": (atype or "subagent"),
                    "kind": "subagent",
                    "active": (now - smt) < ACTIVE_WINDOW,
                    "age": round(now - smt, 1),
                    "desc": (desc or "")[:80],
                    "hue": hue,
                })
                links.append({"source": sess_id, "target": nid})

            # agentes de workflow — saem DIRETO da sessão principal (sem nó intermediário)
            for sf in wf_files:
                try:
                    smt = os.path.getmtime(sf)
                except OSError:
                    continue
                if (now - smt) > AGENT_WINDOW:
                    continue  # terminou -> fecha
                aid = os.path.basename(sf)[len("agent-"):-len(".jsonl")]
                meta_path = sf[:-len(".jsonl")] + ".meta.json"
                atype, desc = _read_agent_meta(meta_path)
                agent_active = (now - smt) < ACTIVE_WINDOW

                nid = "agent:" + aid
                add_node({
                    "id": nid,
                    "label": (atype or "agent"),
                    "kind": "subagent",
                    "active": agent_active,
                    "age": round(now - smt, 1),
                    "desc": (desc or "")[:80],
                    "hue": hue,
                })
                links.append({"source": sess_id, "target": nid})

    # liga cada bola de worktree na sessão principal do projeto-pai (se existir)
    for parent_project, wt_sess_id in worktree_links:
        principal = project_principal.get(parent_project)
        if principal and principal["id"] in seen and wt_sess_id in seen:
            links.append({"source": principal["id"], "target": wt_sess_id})

    return {"ts": now, "nodes": nodes, "links": links}


def get_graph_cached():
    now = time.time()
    if _cache["data"] is None or (now - _cache["ts"]) > CACHE_TTL:
        _cache["data"] = build_graph()
        _cache["ts"] = now
    return _cache["data"]


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")

    def do_GET(self):
        if self.path.startswith("/graph.json") or self.path == "/":
            payload = json.dumps(get_graph_cached()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_response(404)
            self._cors()
            self.end_headers()

    def log_message(self, *args):
        pass  # silêncio


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"[wpa] coletor servindo grafo em http://127.0.0.1:{PORT}/graph.json")
    print(f"[wpa] ACTIVE_WINDOW={ACTIVE_WINDOW}s  RECENT_WINDOW={RECENT_WINDOW}s")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[wpa] encerrando")


if __name__ == "__main__":
    main()
