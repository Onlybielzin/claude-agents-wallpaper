<img src="assets/icon.png" width="84" align="right" alt="VingsForge">

# Claude Agents Wallpaper

Wallpaper animado para **Hyprland/Wayland** que mostra **ao vivo os agentes e
subagentes do Claude Code** rodando na máquina, num grafo *force-directed* estilo
*graph view* do Obsidian — flutuando, transparente, por cima do seu wallpaper.

Vem junto um **painel de controle** (atalho `SUPER+ALT+W`) pra buscar wallpapers no
Pinterest, gerenciar o ciclo de imagens e configurar tudo.

![grafo de agentes sobre o wallpaper](docs/preview.png)

## O que aparece no grafo

- Cada **sessão** do Claude Code é um nó (rótulo = título da conversa). Quanto mais
  conexões, maior o nó.
- Cada **subagente** (`Task`/`Explore`/workflow) sai **direto da sessão dona** e
  herda a **cor** dela — cada sessão vira um cluster colorido.
- **Worktrees** viram uma "bola" com o nome do branch (⎇) ligada à sessão principal
  do projeto-pai.
- Um nó **pulsa** quando está "pensando", e **pulsos de luz** viajam pelas arestas
  da sessão até os agentes ativos (efeito sináptico).
- Quando um workflow termina, os agentes **fecham** sozinhos.

## Arquitetura

```
┌─ collector/serve.py ─┐   varre ~/.claude/projects/** (só leitura)
│  monta o grafo       │ ─> http://127.0.0.1:8787/graph.json  (CORS liberado)
└──────────────────────┘
            │  fetch a cada 0.8s
            ▼
┌─ wallpaper/ (web) ───┐   Canvas force-graph (HTML+JS, sem libs externas)
│  index.html + graph.js
└──────────────────────┘
            │  carregado por
            ▼
┌─ host/wallpaper_host.py ─┐  GTK4 + WebKitGTK numa superfície wlr-layer-shell
│  camada BOTTOM, transparente │  (acima do swaybg, abaixo das janelas)
└──────────────────────────┘

┌─ panel/ (painel de controle) ─┐  GTK4+WebKit (janela) + backend Python (8799)
│  Buscar · Baixados · Config    │  atalho SUPER+ALT+W
└────────────────────────────────┘
```

> **Por que host próprio e não `linux-wallpaperengine`?** O motor web (CEF) dele
> crasha neste setup (Wayland+NVIDIA: *"close symbol missing"* do `libcef.so`).
> O host em GTK4+WebKit é leve, é layer-shell de verdade, e reaproveita a página web.

## Stack — tudo que o projeto usa

Sem framework, **zero dependências pip** e **zero bibliotecas JS externas** (nada de CDN).

**Linguagens**
- Python 3 (apenas a stdlib)
- JavaScript (vanilla, ES5) + HTML5 **Canvas 2D** + CSS
- Bash (scripts de start/restart/ciclo/install)

**GUI & renderização**
- **GTK 4** via PyGObject (`gi`)
- **WebKitGTK 6.0** (motor web que renderiza a página)
- **gtk4-layer-shell** (`wlr-layer-shell`) — ancora o wallpaper na camada de fundo
- Compositing com 1 processo WebKit compartilhado entre monitores (`related_view`)

**Python stdlib** (sem pip): `http.server`, `json`, `subprocess`, `glob`,
`hashlib`, `shutil`, `urllib`, `re`, `os`, `time`, `argparse`.

**Sistema / Wayland**
- **Hyprland** + `hyprctl` (monitores, regras de janela, keybind)
- **wlr-layer-shell** (camada bottom, transparente)
- `swaybg` (imagem de fundo, por baixo do grafo)
- `grim` (captura de tela — só em dev/verificação)

**Ferramentas externas**
- **gallery-dl** — baixa wallpapers do Pinterest (busca)
- **ImageMagick** (`convert`, `identify`) — redimensiona ícones e lê dimensões
- `gtk-update-icon-cache`, `update-desktop-database` — usados no `install.sh`

**Integração**
- **Claude Code** — fonte de dados: lê (só leitura) `~/.claude/projects/**`
- **Omarchy** — `wallpaper-cycle` + pasta de `backgrounds` do tema
- `claude` CLI (`-p`) — IA opcional pra interpretar a busca (atualmente desativada)

**Empacotamento**
- Entrada `.desktop` + ícone no tema **hicolor** (app no launcher/taskbar)
- `install.sh` idempotente (symlinks, ícone, launcher, autostart)

## Pré-requisitos (Arch)

```bash
sudo pacman -S python-gobject gtk4 gtk4-layer-shell webkitgtk-6.0 imagemagick
# o painel usa gallery-dl (já presente via pin-wallpaper) e o CLI `claude`
```

Hyprland/Wayland. Sem dependências Python além da stdlib.

## Instalar

```bash
git clone https://github.com/Onlybielzin/claude-agents-wallpaper.git
cd claude-agents-wallpaper
./install.sh
```

`install.sh` (idempotente) cria os symlinks em `~/.local/bin` (`wpa-start`,
`wpa-graph`, `wpa-cycle`, `wpa-panel`), instala o ícone do app, a entrada
`.desktop` (launcher) e as linhas de autostart no Hyprland. Atalho sugerido em
`~/.config/hypr/bindings.conf`:

```
bindd = SUPER ALT, W, Wallpaper panel, exec, wpa-panel
```

## Rodar

```bash
./run.sh        # coletor + grafo nos monitores de ~/.config/wpa/config.json
wpa-panel       # abre o painel de controle (ou SUPER+ALT+W)
```

`run.sh` sobe o coletor e chama `bin/graph-restart.sh`, que lança o host com o
`LD_PRELOAD` do gtk4-layer-shell nos monitores configurados.

## Painel de controle (`SUPER+ALT+W`)

- **Buscar** — digita um termo, busca no Pinterest (`gallery-dl`), filtra paisagem +
  resolução, mostra um grid; você escolhe (selecionar tudo / limpar) e adiciona ao ciclo.
- **Baixados** — grade dos wallpapers no ciclo do tema atual; selecionar tudo /
  limpar / **remover do ciclo**.
- **Config** — liga/desliga o grafo, escolhe em **quais monitores** ele aparece, e o
  **intervalo de troca** do wallpaper.

## Configuração

`~/.config/wpa/config.json` (gerenciado pelo painel):

```json
{ "monitors": ["DP-1","DP-3"], "graphEnabled": true, "cycleSeconds": 300 }
```

Variáveis de ambiente do **coletor**:

| var | padrão | o que faz |
|-----|--------|-----------|
| `WPA_PORT`   | `8787` | porta HTTP do coletor |
| `WPA_ACTIVE` | `4`    | segundos pra um nó contar como "pensando" |
| `WPA_AGENT`  | `90`   | segundos que um subagente fica visível após a última escrita |
| `WPA_RECENT` | `1200` | janela (s) pra incluir uma sessão no grafo (20 min) |

Visual: constantes de força/paleta/sinapse no topo de `wallpaper/js/graph.js`
(`REPULSION`, `SPRING`, `GRAVITY`, `STYLE`, `SYN_*`); o filtro escuro fica no
`#bg` do `wallpaper/index.html`.

## Autostart (Hyprland)

`~/.config/hypr/autostart.conf`:

```
exec-once = ~/.local/bin/wpa-cycle   # ciclo de imagens (intervalo do config)
exec-once = ~/.local/bin/wpa-start   # coletor + grafo
```

Symlinks em `~/.local/bin/`: `wpa-start`, `wpa-graph`, `wpa-cycle`, `wpa-panel`.

## Como os dados são lidos

- Sessões: `~/.claude/projects/<projeto>/<id>.jsonl` (título via evento `aiTitle`).
- Subagentes: `~/.claude/projects/<projeto>/<id>/subagents/**/agent-*.jsonl`
  (+ `*.meta.json` com `agentType`/`description`).
- "Pensando" = `mtime` recente do `.jsonl`. **Nada é escrito** nos arquivos do Claude.

## Desempenho

~495 MB de RAM (PSS) com o grafo em 3 monitores — o host usa **um único processo
WebKit compartilhado** entre as telas (`related_view`) e desliga features que não usa.

## Verificar sem mexer na tela

```bash
WPA_PORT=8787 python3 collector/serve.py &
chromium --headless=new --disable-gpu --no-sandbox \
  --window-size=1280,800 --virtual-time-budget=7000 \
  --screenshot=/tmp/shot.png "file://$PWD/wallpaper/index.html"
```

## Licença

MIT.
