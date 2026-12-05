// Task explorer: filter the exported sample tasks and inspect each with every model's answer.
(async function () {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v) => (v === null || v === undefined ? "–" : typeof v === "string" ? v : JSON.stringify(v));
  const ICON_OK = '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const ICON_BAD = '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';

  const data = await (await fetch("data/tasks.json")).json();
  const { tasks, models } = data;
  const PAGE = 48;
  let shown = PAGE;

  const state = { gen: new Set(), level: new Set(), family: new Set(), outcome: "all" };
  const params = new URLSearchParams(location.hash.slice(1));
  for (const k of ["gen", "level", "family"]) (params.get(k) || "").split(",").filter(Boolean).forEach((v) => state[k].add(v));
  if (params.get("outcome")) state.outcome = params.get("outcome");

  const missedBy = (t) => models.filter((m) => t.preds[m.key] && !t.preds[m.key].correct);
  const answeredBy = (t) => models.filter((m) => t.preds[m.key]);

  function count(key, val) {
    return tasks.filter((t) => String(t[key]) === String(val)).length;
  }

  function chipGroup(el, key, values, label = (v) => v) {
    el.innerHTML = values
      .map((v) => `<label class="chip"><input type="checkbox" name="${key}" value="${esc(v)}" ${state[key].has(String(v)) ? "checked" : ""}><span>${esc(label(v))} <span class="c">${count(key === "gen" ? "generator" : key === "level" ? "difficulty" : "family", v)}</span></span></label>`)
      .join("");
    el.addEventListener("change", (e) => {
      const i = e.target;
      i.checked ? state[key].add(i.value) : state[key].delete(i.value);
      shown = PAGE;
      render();
    });
  }

  const gens = [...new Set(tasks.map((t) => t.generator))].sort();
  const fams = [...new Set(tasks.map((t) => t.family))].sort((a, b) => (a === "standard") - (b === "standard") || a.localeCompare(b));
  chipGroup($("#f-gen"), "gen", gens, (g) => g.replace("_", " "));
  chipGroup($("#f-level"), "level", [1, 2, 3, 4, 5, 6, 7]);
  chipGroup($("#f-family"), "family", fams);
  for (const r of document.querySelectorAll('input[name="outcome"]')) {
    r.checked = r.value === state.outcome;
    r.addEventListener("change", () => { state.outcome = r.value; shown = PAGE; render(); });
  }
  $("#reset").addEventListener("click", () => {
    state.gen.clear(); state.level.clear(); state.family.clear(); state.outcome = "all"; shown = PAGE;
    document.querySelectorAll(".filters input").forEach((i) => (i.checked = i.type === "radio" ? i.value === "all" : false));
    render();
  });
  $("#more").addEventListener("click", () => { shown += PAGE; render(); });

  function filtered() {
    return tasks.filter((t) =>
      (!state.gen.size || state.gen.has(t.generator)) &&
      (!state.level.size || state.level.has(String(t.difficulty))) &&
      (!state.family.size || state.family.has(t.family)) &&
      (state.outcome === "all" ||
        (state.outcome === "missed" && missedBy(t).length > 0) ||
        (state.outcome === "clean" && answeredBy(t).length > 0 && missedBy(t).length === 0)));
  }

  function marks(t) {
    return models
      .filter((m) => t.preds[m.key])
      .map((m) => {
        const p = t.preds[m.key];
        return p.correct
          ? `<span class="ok" title="${esc(m.name)}: correct">${ICON_OK}${esc(m.short)}</span>`
          : `<span class="bad" title="${esc(m.name)}: answered ${esc(fmt(p.pred))}">${ICON_BAD}${esc(m.short)} <b>${esc(fmt(p.pred))}</b></span>`;
      })
      .join("");
  }

  function card(t) {
    const miss = missedBy(t).length > 0;
    return `<button type="button" class="card${miss ? " missed" : ""}" data-id="${esc(t.id)}" aria-label="Inspect task ${esc(t.id)}">
      <span class="thumb"><img loading="lazy" src="${esc(t.image)}" alt="${esc(t.generator.replace("_", " "))} task image, level ${t.difficulty}" width="400" height="300"></span>
      <span class="meta"><span class="mono">${esc(t.id)}</span><span>level ${t.difficulty} · ${esc(t.family)}</span></span>
      <span class="q">${esc(t.question)}</span>
      <span class="ans">Reference: <b>${esc(fmt(t.answer))}</b>${t.tolerance ? ` <span class="muted">±${t.tolerance}</span>` : ""}</span>
      <span class="marks">${marks(t) || '<span class="muted">No model answers in the sample</span>'}</span>
    </button>`;
  }

  function writeHash() {
    const p = new URLSearchParams();
    for (const k of ["gen", "level", "family"]) if (state[k].size) p.set(k, [...state[k]].join(","));
    if (state.outcome !== "all") p.set("outcome", state.outcome);
    const h = p.toString();
    history.replaceState(null, "", h ? `#${h}` : location.pathname);
  }

  function render() {
    const list = filtered();
    $("#count").textContent = list.length;
    const missed = list.filter((t) => missedBy(t).length).length;
    $("#count-missed").textContent = missed ? `${missed} with at least one wrong model answer` : "no wrong model answers in this selection";
    $("#cards").innerHTML = list.length
      ? list.slice(0, shown).map(card).join("")
      : `<div class="empty">No sample task matches every filter. <button class="linkbtn" type="button" onclick="document.getElementById('reset').click()">Clear the filters</button></div>`;
    $("#more").hidden = list.length <= shown;
    $("#more").textContent = `Show ${Math.min(PAGE, list.length - shown)} more`;
    writeHash();
  }

  const dlg = $("#detail");
  $("#cards").addEventListener("click", (e) => {
    const c = e.target.closest(".card");
    if (!c) return;
    const t = tasks.find((x) => x.id === c.dataset.id);
    const rows = models
      .filter((m) => t.preds[m.key])
      .map((m) => {
        const p = t.preds[m.key];
        return `<tr><th><span class="model-name"><span class="swatch" style="background:${m.color}"></span>${esc(m.short)}</span></th>
          <td><span class="verdict ${p.correct ? "ok" : "bad"}">${p.correct ? ICON_OK : ICON_BAD}${esc(fmt(p.pred))}</span></td></tr>`;
      })
      .join("");
    const raws = models.filter((m) => t.preds[m.key]).map((m) => `${m.short}: ${t.preds[m.key].raw}`).join("\n\n");
    dlg.innerHTML = `<button class="x" type="button" aria-label="Close">${ICON_BAD}</button>
      <div class="detail-grid"><div class="img"><img src="${esc(t.image)}" alt="${esc(t.generator)} task image"></div>
      <div class="info"><p class="muted mono" style="margin-bottom:4px">${esc(t.id)} · level ${t.difficulty} · ${esc(t.qtype)}</p>
      <h2>${esc(t.question)}</h2>
      <table class="readings">
        <tr><th>Reference</th><td><b>${esc(fmt(t.answer))}</b>${t.tolerance ? ` ±${t.tolerance}` : ""} <span class="muted">from scene parameters</span></td></tr>
        <tr><th>Measured</th><td><b>${esc(fmt(t.derived))}</b> <span class="muted">${esc(t.method)}</span></td></tr>
        ${t.detail ? `<tr><th>Check</th><td class="muted">${esc(t.detail)}</td></tr>` : ""}
        ${rows}
      </table>
      ${raws ? `<details class="raw"><summary>Raw model replies</summary><pre>${esc(raws)}</pre></details>` : ""}
      </div></div>`;
    dlg.showModal();
    $(".x", dlg).focus();
  });
  dlg.addEventListener("click", (e) => { if (e.target === dlg || e.target.closest(".x")) dlg.close(); });

  render();
})();
