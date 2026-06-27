/* Grafo force-directed estilo Obsidian dos agentes do Claude Code.
   Vanilla JS + Canvas, sem dependências. Busca graph.json e anima. */
(function () {
    "use strict";

    var canvas = document.getElementById("c");
    var ctx = canvas.getContext("2d");
    var statusEl = document.getElementById("status");

    var DPR = 1, W = 0, H = 0;
    function resize() {
        DPR = Math.min(window.devicePixelRatio || 1, 2);
        W = window.innerWidth;
        H = window.innerHeight;
        canvas.width = Math.floor(W * DPR);
        canvas.height = Math.floor(H * DPR);
        canvas.style.width = W + "px";
        canvas.style.height = H + "px";
        ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    }
    window.addEventListener("resize", resize);
    resize();

    // ---- raio + brilho por tipo (a COR vem do hue do dono) ----
    var STYLE = {
        session:  { r: 13, sat: 68, light: 72 },  // dono: maior e mais claro
        subagent: { r: 7,  sat: 62, light: 60 },
        workflow: { r: 9,  sat: 55, light: 64 }
    };
    // cor HSL a partir do hue da sessão dona (mesma cor pro cluster inteiro)
    function hsl(hue, s, l, a) {
        return "hsla(" + hue + "," + s + "%," + l + "%," + a + ")";
    }

    // sinapse: pulsos de luz viajando nas arestas ativas
    var SYN_COUNT = 2;     // pulsos por aresta
    var SYN_SPEED = 0.55;  // velocidade (frações de aresta por segundo)
    var SYN_R = 2.2;       // raio do pulso

    // ---- estado da simulação ----
    var nodesById = {};      // id -> node {x,y,vx,vy,...}
    var nodes = [];          // array vivo
    var links = [];          // {a, b} referências a nós
    var t0 = performance.now();

    function rnd(a, b) { return a + Math.random() * (b - a); }

    function ingest(graph) {
        var incoming = {};
        var i, n;
        for (i = 0; i < graph.nodes.length; i++) {
            incoming[graph.nodes[i].id] = graph.nodes[i];
        }

        // adiciona / atualiza
        for (i = 0; i < graph.nodes.length; i++) {
            var g = graph.nodes[i];
            var ex = nodesById[g.id];
            if (!ex) {
                // nasce perto do centro com leve dispersão
                ex = {
                    id: g.id,
                    x: W / 2 + rnd(-120, 120),
                    y: H / 2 + rnd(-120, 120),
                    vx: 0, vy: 0,
                    alpha: 0,          // fade-in
                    born: performance.now()
                };
                nodesById[g.id] = ex;
                nodes.push(ex);
            }
            ex.kind = g.kind;
            ex.label = g.label;
            ex.active = !!g.active;
            ex.age = g.age;
            ex.desc = g.desc || "";
            ex.hue = (typeof g.hue === "number") ? g.hue : 210;
            ex.worktree = !!g.worktree;
            ex.wtname = g.wtname || "";
            ex.dead = false;
        }

        // marca mortos (saíram do grafo) pra fade-out
        for (i = 0; i < nodes.length; i++) {
            if (!incoming[nodes[i].id]) nodes[i].dead = true;
        }

        // reconstrói links por referência
        links = [];
        for (i = 0; i < graph.links.length; i++) {
            var a = nodesById[graph.links[i].source];
            var b = nodesById[graph.links[i].target];
            if (a && b) links.push({ a: a, b: b });
        }

        // contagem de grau pra dar peso (sessões com muitos filhos = maiores)
        for (i = 0; i < nodes.length; i++) nodes[i].deg = 0;
        for (i = 0; i < links.length; i++) { links[i].a.deg++; links[i].b.deg++; }
    }

    // ---- forças ----
    var REPULSION = 16000;    // empurrão entre nós
    var SPRING = 0.010;       // mola das arestas
    var SPRING_LEN = 120;     // comprimento de repouso
    var GRAVITY = 0.0008;     // puxa pro centro (fraco = espalha mais)
    var DAMP = 0.88;          // atrito
    var MAXV = 14;
    var VFLOOR = 0.35;        // abaixo disso a velocidade vira 0 (assenta de vez)
    var REP_CUTOFF2 = 360000; // alcance² da repulsão (~600px)

    var simEnergy = 999;   // energia cinética da simulação (p/ FPS adaptativo)
    var anyLively = true;  // algum nó pensando/aparecendo/sumindo
    function step() {
        var i, j, n, m;
        var cx = W / 2, cy = H / 2;
        var energy = 0, lively = false;

        // repulsão O(n^2) — ok pra algumas centenas de nós
        for (i = 0; i < nodes.length; i++) {
            n = nodes[i];
            for (j = i + 1; j < nodes.length; j++) {
                m = nodes[j];
                var dx = n.x - m.x, dy = n.y - m.y;
                var d2 = dx * dx + dy * dy + 0.01;
                if (d2 > REP_CUTOFF2) continue; // ignora longe (perf)
                var d = Math.sqrt(d2);
                var f = REPULSION / d2;
                var ux = dx / d, uy = dy / d;
                n.vx += ux * f; n.vy += uy * f;
                m.vx -= ux * f; m.vy -= uy * f;
            }
        }

        // molas das arestas
        for (i = 0; i < links.length; i++) {
            n = links[i].a; m = links[i].b;
            var lx = m.x - n.x, ly = m.y - n.y;
            var ld = Math.sqrt(lx * lx + ly * ly) + 0.01;
            var fr = (ld - SPRING_LEN) * SPRING;
            var ax = (lx / ld) * fr, ay = (ly / ld) * fr;
            n.vx += ax; n.vy += ay;
            m.vx -= ax; m.vy -= ay;
        }

        // gravidade + integração
        for (i = 0; i < nodes.length; i++) {
            n = nodes[i];
            n.vx += (cx - n.x) * GRAVITY;
            n.vy += (cy - n.y) * GRAVITY;
            n.vx *= DAMP; n.vy *= DAMP;
            // piso de velocidade: zera micro-tremor pra o grafo ASSENTAR de vez
            // (senão a gravidade vs repulsão deixa um residual que nunca fica ocioso)
            if (n.vx < VFLOOR && n.vx > -VFLOOR) n.vx = 0;
            if (n.vy < VFLOOR && n.vy > -VFLOOR) n.vy = 0;
            // clamp velocidade
            if (n.vx > MAXV) n.vx = MAXV; else if (n.vx < -MAXV) n.vx = -MAXV;
            if (n.vy > MAXV) n.vy = MAXV; else if (n.vy < -MAXV) n.vy = -MAXV;
            n.x += n.vx; n.y += n.vy;
            energy += n.vx * n.vx + n.vy * n.vy;

            // fade in/out
            if (n.dead) {
                n.alpha -= 0.04; lively = true;
            } else if (n.alpha < 1) {
                n.alpha += 0.05; lively = true;
            }
            if (n.active) lively = true;  // pulsando/sinapse -> precisa de FPS alto
        }

        // remove nós totalmente sumidos
        for (i = nodes.length - 1; i >= 0; i--) {
            if (nodes[i].dead && nodes[i].alpha <= 0) {
                delete nodesById[nodes[i].id];
                nodes.splice(i, 1);
            }
        }
        simEnergy = energy;
        anyLively = lively;
    }

    // ---- render ----
    function draw(now) {
        var time = (now - t0) / 1000;
        ctx.clearRect(0, 0, W, H);

        // arestas + sinapses
        ctx.lineWidth = 1;
        for (var i = 0; i < links.length; i++) {
            var a = links[i].a, b = links[i].b;
            var al = Math.min(a.alpha, b.alpha);
            var lit = a.active || b.active;
            // aresta herda a cor do dono (o nó-pai, normalmente a sessão)
            var ehue = (a.kind === "session") ? a.hue : b.hue;
            ctx.strokeStyle = lit
                ? hsl(ehue, 75, 70, 0.5 * al)
                : hsl(ehue, 55, 65, 0.28 * al);
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();

            // efeito sináptico: pulsos de luz viajam do pai (a) ao filho (b)
            if (lit) {
                var dx = b.x - a.x, dy = b.y - a.y;
                for (var k = 0; k < SYN_COUNT; k++) {
                    // posição 0->1 ao longo da aresta, defasada por pulso e por aresta
                    var p = (time * SYN_SPEED + k / SYN_COUNT + i * 0.13) % 1;
                    var px = a.x + dx * p, py = a.y + dy * p;
                    // brilha mais no meio do trajeto
                    var fade = Math.sin(p * Math.PI);
                    var pr = SYN_R * (0.6 + 0.4 * fade);
                    var pg = ctx.createRadialGradient(px, py, 0, px, py, pr * 3);
                    pg.addColorStop(0, hsl(ehue, 95, 78, 0.9 * fade * al));
                    pg.addColorStop(1, hsl(ehue, 95, 78, 0));
                    ctx.fillStyle = pg;
                    ctx.beginPath();
                    ctx.arc(px, py, pr * 3, 0, 6.2832);
                    ctx.fill();
                }
            }
        }

        // nós
        for (i = 0; i < nodes.length; i++) {
            var n = nodes[i];
            var s = STYLE[n.kind] || STYLE.subagent;
            // mais conexões = nó maior (cresce pela raiz do grau)
            var r = s.r + Math.sqrt(n.deg || 0) * 2.6;
            var a = n.alpha;
            var hue = n.hue;

            // glow BASE em todos os nós: garante que o grafo apareça mesmo
            // sobre wallpaper escuro.
            var baseR = r + 10;
            var bgrad = ctx.createRadialGradient(n.x, n.y, r * 0.3, n.x, n.y, baseR);
            bgrad.addColorStop(0, hsl(hue, 90, 60, 0.55 * a));
            bgrad.addColorStop(1, hsl(hue, 90, 60, 0));
            ctx.fillStyle = bgrad;
            ctx.beginPath();
            ctx.arc(n.x, n.y, baseR, 0, 6.2832);
            ctx.fill();

            // brilho pulsante EXTRA se "pensando" (na cor do dono)
            if (n.active) {
                var pulse = 0.5 + 0.5 * Math.sin(time * 3 + n.x * 0.05);
                var gr = r + 12 + pulse * 16;
                var grad = ctx.createRadialGradient(n.x, n.y, r * 0.5, n.x, n.y, gr);
                grad.addColorStop(0, hsl(hue, 95, 68, 0.55 * a));
                grad.addColorStop(1, hsl(hue, 95, 68, 0));
                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.arc(n.x, n.y, gr, 0, 6.2832);
                ctx.fill();
            }

            // disco do nó (cor do dono) — claro pra contrastar com o fundo
            ctx.fillStyle = hsl(hue, s.sat, Math.min(s.light + 8, 86), a);
            ctx.beginPath();
            ctx.arc(n.x, n.y, r, 0, 6.2832);
            ctx.fill();

            // anel: sessão (dono) ganha um aro mais forte da própria cor
            if (n.kind === "session") {
                ctx.strokeStyle = hsl(hue, 80, 80, 0.5 * a);
                ctx.lineWidth = 2;
            } else {
                ctx.strokeStyle = "rgba(255,255,255," + (0.10 * a) + ")";
                ctx.lineWidth = 1;
            }
            ctx.stroke();

            // bola de worktree: aro externo extra (marcador)
            if (n.worktree) {
                ctx.strokeStyle = hsl(hue, 70, 78, 0.55 * a);
                ctx.lineWidth = 1.5;
                ctx.beginPath();
                ctx.arc(n.x, n.y, r + 4.5, 0, 6.2832);
                ctx.stroke();
            }

            // rótulo (leve tom da cor do dono); worktree mostra o branch (⎇)
            if (n.kind === "session" || n.active) {
                var lbl = n.worktree ? ("⎇ " + (n.wtname || n.label)) : n.label;
                ctx.font = (n.kind === "session" ? "12px" : "11px") + " ui-monospace, monospace";
                ctx.textAlign = "center";
                // contorno escuro pra legibilidade sobre a imagem (sem sombra = sem rastro)
                ctx.lineJoin = "round";
                ctx.lineWidth = 3;
                ctx.strokeStyle = "rgba(0,0,0," + (0.7 * a) + ")";
                ctx.strokeText(lbl || "", n.x, n.y + r + 13);
                ctx.fillStyle = hsl(hue, 45, 90, 0.95 * a);
                ctx.fillText(lbl || "", n.x, n.y + r + 13);
            }
        }
    }

    // Loop principal via setInterval a 30 fps — NÃO usar requestAnimationFrame:
    // ele dispara na taxa do monitor (aqui há telas de 144Hz e 240Hz!), o que
    // faz o GTK compor a superfície centenas de vezes/s e estoura a CPU.
    // setInterval fixa em 30fps e ainda é "afrouxado" pelo browser quando a
    // superfície fica encoberta (economiza CPU); o keep-alive do host garante
    // que volte a animar quando reaparece.
    var FPS = parseInt(new URLSearchParams(location.search).get("fps"), 10);
    if (!(FPS >= 1 && FPS <= 144)) FPS = 30;
    var FRAME_MS = 1000 / FPS;
    var IDLE_MS = 1000 / 4;        // FPS adaptativo: ocioso/assentado cai p/ 4fps
    var ENERGY_EPS = 4;           // energia cinética abaixo disso = grafo assentado
    var lastDraw = 0;
    // FPS adaptativo: roda no FPS cheio só quando há atividade (agente pensando,
    // sinapse, nó aparecendo/sumindo ou ainda se movendo). Parado e sem agente
    // (a maior parte do tempo) cai p/ 4fps -> ~5x menos CPU. A trava de FPS evita
    // rodar na taxa do monitor (até 240Hz aqui).
    function frame(now) {
        requestAnimationFrame(frame);
        var lively = anyLively || simEnergy > ENERGY_EPS;
        var interval = lively ? FRAME_MS : IDLE_MS;
        if (now - lastDraw < interval - 1.5) return;
        lastDraw = now;
        step();
        draw(now);
    }
    requestAnimationFrame(frame);

    // ---- polling do coletor ----
    var lastOk = 0;
    function poll() {
        var url = window.WPA_ENDPOINT + (window.WPA_ENDPOINT.indexOf("?") >= 0 ? "&" : "?") + "_=" + Date.now();
        fetch(url, { cache: "no-store" })
            .then(function (r) { return r.json(); })
            .then(function (g) {
                ingest(g);
                lastOk = Date.now();
                var act = 0, total = g.nodes.length;
                for (var i = 0; i < g.nodes.length; i++) if (g.nodes[i].active) act++;
                statusEl.innerHTML = "claude agents · <b>" + total + "</b> nós · <b>" + act + "</b> pensando";
            })
            .catch(function () {
                if (Date.now() - lastOk > 4000) {
                    statusEl.textContent = "coletor offline (" + window.WPA_ENDPOINT + ")";
                }
            });
    }
    poll();
    setInterval(poll, 800);
})();
