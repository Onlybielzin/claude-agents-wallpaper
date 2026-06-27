"use strict";

// ---- tabs ----
document.querySelectorAll(".tab").forEach(function (t) {
    t.addEventListener("click", function () {
        document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
        document.querySelectorAll(".tab-panel").forEach(x => x.classList.remove("active"));
        t.classList.add("active");
        document.getElementById("tab-" + t.dataset.tab).classList.add("active");
        if (t.dataset.tab === "config") loadMonitors();
        if (t.dataset.tab === "gallery") loadGallery();
    });
});

// =================== BUSCAR ===================
var grid = document.getElementById("grid");
var selStatus = document.getElementById("search-status");
var selected = new Set();
var thumbEls = {};   // id -> elemento

function updateSelCount() {
    document.getElementById("sel-count").textContent = selected.size + " selecionados";
    document.getElementById("btn-add").disabled = selected.size === 0;
}

function setSearchSel(id, el, on) {
    if (on) { selected.add(id); el.classList.add("sel"); }
    else { selected.delete(id); el.classList.remove("sel"); }
}

function renderItems(term, items) {
    grid.innerHTML = "";
    selected.clear();
    thumbEls = {};
    updateSelCount();
    if (!items.length) {
        selStatus.textContent = 'Nada encontrado para "' + term + '". Tenta outro termo.';
        return;
    }
    selStatus.textContent = 'Pinterest: "' + term + '" · ' + items.length + " candidatos (paisagem) · clique pra escolher";
    items.forEach(function (it) {
        var d = document.createElement("div");
        d.className = "thumb" + (it.in_cycle ? " dup" : "");
        d.innerHTML = '<img loading="lazy" src="/api/thumb/' + it.id + '">' +
            '<span class="meta">' + it.w + "×" + it.h + "</span>";
        thumbEls[it.id] = d;
        d.addEventListener("click", function () {
            setSearchSel(it.id, d, !selected.has(it.id));
            updateSelCount();
        });
        grid.appendChild(d);
    });
}

document.getElementById("s-all").addEventListener("click", function () {
    Object.keys(thumbEls).forEach(function (id) { setSearchSel(id, thumbEls[id], true); });
    updateSelCount();
});
document.getElementById("s-none").addEventListener("click", function () {
    Object.keys(thumbEls).forEach(function (id) { setSearchSel(id, thumbEls[id], false); });
    updateSelCount();
});

document.getElementById("btn-search").addEventListener("click", doSearch);
document.getElementById("vibe").addEventListener("keydown", function (e) {
    if (e.key === "Enter") doSearch();
});

function doSearch() {
    var vibe = document.getElementById("vibe").value.trim();
    var count = parseInt(document.getElementById("count").value, 10) || 12;
    if (!vibe) { selStatus.textContent = "digite uma vibe primeiro"; return; }
    var btn = document.getElementById("btn-search");
    btn.disabled = true;
    selStatus.classList.remove("err");
    selStatus.textContent = "🔎 buscando no Pinterest… (pode levar alguns segundos)";
    grid.innerHTML = "";
    fetch("/api/search", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ vibe: vibe, count: count })
    }).then(r => r.json()).then(function (res) {
        renderItems(res.term, res.items || []);
    }).catch(function () {
        selStatus.classList.add("err");
        selStatus.textContent = "erro na busca (o backend está rodando?)";
    }).finally(function () { btn.disabled = false; });
}

document.getElementById("btn-add").addEventListener("click", function () {
    if (!selected.size) return;
    var btn = document.getElementById("btn-add");
    btn.disabled = true;
    fetch("/api/add", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ids: Array.from(selected) })
    }).then(r => r.json()).then(function (res) {
        selStatus.classList.remove("err");
        selStatus.textContent = "✓ " + res.added + " adicionado(s) ao ciclo (total: " + res.total + ")";
        // marca como já-no-ciclo
        document.querySelectorAll(".thumb.sel").forEach(function (el) { el.classList.add("dup"); el.classList.remove("sel"); });
        selected.clear(); updateSelCount();
    }).catch(function () {
        selStatus.classList.add("err"); selStatus.textContent = "erro ao adicionar";
    }).finally(function () { btn.disabled = false; });
});

// =================== BAIXADOS (no ciclo) ===================
var gGrid = document.getElementById("gallery-grid");
var gStatus = document.getElementById("gallery-status");
var gSelected = new Set();
var gEls = {};   // file -> elemento

function updateGSel() {
    document.getElementById("g-sel").textContent = gSelected.size + " selecionados";
    document.getElementById("g-remove").disabled = gSelected.size === 0;
}
function setGSel(file, el, on) {
    if (on) { gSelected.add(file); el.classList.add("sel"); }
    else { gSelected.delete(file); el.classList.remove("sel"); }
}

function loadGallery() {
    gGrid.innerHTML = '<div class="status">carregando…</div>';
    gSelected.clear(); gEls = {}; updateGSel();
    fetch("/api/cycle").then(r => r.json()).then(function (res) {
        gGrid.innerHTML = "";
        var items = res.items || [];
        document.getElementById("g-head").textContent =
            "tema " + (res.theme || "?") + " · " + items.length + " no ciclo";
        if (!items.length) {
            gStatus.textContent = "nenhum wallpaper no ciclo ainda — adicione pela aba Buscar.";
            return;
        }
        gStatus.textContent = "clique pra selecionar; depois remova do ciclo.";
        items.forEach(function (it) {
            var d = document.createElement("div");
            d.className = "thumb";
            d.innerHTML = '<img loading="lazy" src="/api/cyclethumb?f=' + encodeURIComponent(it.file) + '">';
            gEls[it.file] = d;
            d.addEventListener("click", function () {
                setGSel(it.file, d, !gSelected.has(it.file));
                updateGSel();
            });
            gGrid.appendChild(d);
        });
    }).catch(function () { gStatus.textContent = "erro ao carregar o ciclo"; });
}

document.getElementById("g-all").addEventListener("click", function () {
    Object.keys(gEls).forEach(function (f) { setGSel(f, gEls[f], true); });
    updateGSel();
});
document.getElementById("g-none").addEventListener("click", function () {
    Object.keys(gEls).forEach(function (f) { setGSel(f, gEls[f], false); });
    updateGSel();
});
document.getElementById("g-refresh").addEventListener("click", loadGallery);
document.getElementById("g-remove").addEventListener("click", function () {
    if (!gSelected.size) return;
    if (!confirm("Remover " + gSelected.size + " wallpaper(s) do ciclo? (apaga os arquivos)")) return;
    var btn = document.getElementById("g-remove");
    btn.disabled = true;
    fetch("/api/remove", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files: Array.from(gSelected) })
    }).then(r => r.json()).then(function (res) {
        gStatus.textContent = "✓ " + res.removed + " removido(s) (restam " + res.total + ")";
        loadGallery();
    }).catch(function () { gStatus.textContent = "erro ao remover"; btn.disabled = false; });
});

// =================== CONFIG (monitores) ===================
var monBox = document.getElementById("monitors");

function loadMonitors() {
    monBox.innerHTML = '<div class="status">carregando monitores…</div>';
    fetch("/api/monitors").then(r => r.json()).then(function (res) {
        document.getElementById("graph-enabled").checked = res.graphEnabled !== false;
        document.getElementById("cycle-min").value = Math.round((res.cycleSeconds || 300) / 60);
        document.getElementById("fps").value = res.fps || 30;
        monBox.innerHTML = "";
        var enabled = new Set(res.enabled || []);
        (res.monitors || []).forEach(function (m) {
            var lbl = document.createElement("label");
            lbl.className = "mon";
            lbl.innerHTML =
                '<input type="checkbox" ' + (enabled.has(m.name) ? "checked" : "") + ' value="' + m.name + '">' +
                '<span class="name">' + m.name + "</span>" +
                '<span class="res">' + m.w + "×" + m.h + "</span>";
            monBox.appendChild(lbl);
        });
        if (!(res.monitors || []).length)
            monBox.innerHTML = '<div class="status">nenhum monitor detectado</div>';
    });
}

document.getElementById("btn-apply").addEventListener("click", function () {
    var enabled = Array.from(monBox.querySelectorAll("input:checked")).map(i => i.value);
    var graphEnabled = document.getElementById("graph-enabled").checked;
    var cycleMin = parseInt(document.getElementById("cycle-min").value, 10) || 5;
    var cycleSeconds = Math.max(cycleMin, 1) * 60;
    var fps = Math.min(Math.max(parseInt(document.getElementById("fps").value, 10) || 30, 1), 144);
    var st = document.getElementById("cfg-status");
    st.textContent = "aplicando…";
    fetch("/api/monitors", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: enabled, graphEnabled: graphEnabled, cycleSeconds: cycleSeconds, fps: fps })
    }).then(r => r.json()).then(function () {
        var msg = !graphEnabled ? "grafo desligado"
            : (enabled.length ? "grafo em: " + enabled.join(", ") : "nenhum monitor selecionado");
        st.textContent = "✓ " + msg + " · " + cycleMin + " min · " + fps + " fps";
    }).catch(function () { st.textContent = "erro ao aplicar"; });
});

// inicial
loadMonitors();
