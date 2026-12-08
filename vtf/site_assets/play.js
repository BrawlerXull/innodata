/* Playground: run any vision model on the verified sample tasks from the browser and compare it with the
   reference models on exactly the same tasks. Calls go straight from this page to the provider with the
   visitor's own key; nothing is sent anywhere else (this is a static site). Grading uses grade.js, a port of
   vtf/grading.py that CI checks against the Python grader on every stored reply. */
(function () {
  "use strict";
  var G = window.VTFGrade;
  var $ = function (s) { return document.querySelector(s); };
  var esc = function (s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  };
  var OK = '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var BAD = '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';

  var PROVIDERS = {
    oracle: { label: "Oracle", key: false, model: false, note: "Returns the verified answer. Must score 100%: a check that grading works." },
    random: { label: "Random guesser", key: false, model: false, note: "Guesses from the answer type only. The chance floor." },
    anthropic: { label: "Anthropic", key: true, model: true, models: ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"],
                 placeholder: "claude-haiku-5-5", note: "Calls api.anthropic.com directly from your browser." },
    openai: { label: "OpenAI", key: true, model: true, placeholder: "a vision model id", note: "Calls api.openai.com directly from your browser." },
    gemini: { label: "Google Gemini", key: true, model: true, placeholder: "a Gemini model id", note: "Calls generativelanguage.googleapis.com directly from your browser." },
    compat: { label: "OpenAI-compatible", key: "optional", model: true, base: true, placeholder: "e.g. qwen2.5vl:7b",
              note: "Any /chat/completions endpoint: Ollama (start it with OLLAMA_ORIGINS=* so the browser may call it), vLLM, LM Studio, OpenRouter." }
  };

  var state = { data: null, running: false, stop: false, results: [] };

  function rngFor(id) {  // deterministic per-task guesser, like the Python random baseline in spirit
    var h = 2166136261;
    for (var i = 0; i < id.length; i++) { h ^= id.charCodeAt(i); h = Math.imul(h, 16777619); }
    return function () { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 100000) / 100000; };
  }

  function imageB64(url) {
    return fetch(url).then(function (r) {
      if (!r.ok) throw new Error("image " + r.status);
      return r.blob();
    }).then(function (b) {
      return new Promise(function (res) {
        var fr = new FileReader();
        fr.onload = function () { res(String(fr.result).split(",")[1]); };
        fr.readAsDataURL(b);
      });
    });
  }

  function httpError(r) {
    return r.text().then(function (t) {
      var e = new Error(r.status + " " + (t || r.statusText).slice(0, 300));
      e.status = r.status;
      throw e;
    });
  }

  function post(url, headers, body) {
    return fetch(url, { method: "POST", headers: Object.assign({ "content-type": "application/json" }, headers), body: JSON.stringify(body) })
      .then(function (r) { return r.ok ? r.json() : httpError(r); });
  }

  function ask(cfg, task, prompt, b64) {
    var p = cfg.provider;
    if (p === "oracle") return Promise.resolve(JSON.stringify({ answer: task.answer }));
    if (p === "random") {
      var r = rngFor(task.id), a;
      if (task.answer_type === "bool") a = r() < 0.5;
      else if (task.answer_type === "enum") a = task.choices[Math.floor(r() * task.choices.length)];
      else if (task.answer_type === "time") a = (1 + Math.floor(r() * 12)) + ":" + String(Math.floor(r() * 60)).padStart(2, "0");
      else if (task.answer_type === "int") a = Math.floor(r() * 13);
      else a = Math.round(r() * 1000) / 10;
      return Promise.resolve(JSON.stringify({ answer: a }));
    }
    if (p === "anthropic") {
      var content = [{ type: "text", text: prompt }];
      if (b64) content.unshift({ type: "image", source: { type: "base64", media_type: "image/png", data: b64 } });
      return post("https://api.anthropic.com/v1/messages", {
        "x-api-key": cfg.key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true"
      }, { model: cfg.model, max_tokens: 4096, messages: [{ role: "user", content: content }] })
        .then(function (j) { return (j.content || []).filter(function (b) { return b.type === "text"; }).map(function (b) { return b.text; }).join(""); });
    }
    if (p === "gemini") {
      var parts = [{ text: prompt }];
      if (b64) parts.unshift({ inline_data: { mime_type: "image/png", data: b64 } });
      return post("https://generativelanguage.googleapis.com/v1beta/models/" + encodeURIComponent(cfg.model) + ":generateContent",
        { "x-goog-api-key": cfg.key }, { contents: [{ role: "user", parts: parts }] })
        .then(function (j) {
          var c = (j.candidates || [])[0];
          return c && c.content ? (c.content.parts || []).map(function (x) { return x.text || ""; }).join("") : "";
        });
    }
    var base = p === "openai" ? "https://api.openai.com/v1" : cfg.base.replace(/\/+$/, "");
    var msg = [{ type: "text", text: prompt }];
    if (b64) msg.push({ type: "image_url", image_url: { url: "data:image/png;base64," + b64 } });
    return post(base + "/chat/completions", cfg.key ? { authorization: "Bearer " + cfg.key } : {},
      { model: cfg.model, messages: [{ role: "user", content: msg }] })
      .then(function (j) { return ((j.choices || [])[0] || {}).message ? j.choices[0].message.content || "" : ""; });
  }

  function withRetry(fn, tries) {
    return fn().catch(function (e) {
      if (tries > 0 && (e.status === 429 || e.status >= 500)) {
        return new Promise(function (r) { setTimeout(r, 2500 * (4 - tries)); }).then(function () { return withRetry(fn, tries - 1); });
      }
      throw e;
    });
  }

  /* ---------- task selection ---------- */
  function selected(name) {
    return Array.prototype.map.call(document.querySelectorAll('input[name="' + name + '"]:checked'), function (i) { return i.value; });
  }

  function pickTasks() {
    var size = selected("size")[0], gens = selected("gen");
    var pool = state.data.tasks.filter(function (t) { return gens.indexOf(t.generator) >= 0; })
      .sort(function (a, b) { return a.id < b.id ? -1 : 1; });
    if (size === "all") return pool;
    var per = size === "98" ? 2 : 1, cells = {}, out = [];
    pool.forEach(function (t) {
      if (size === "hard" && t.difficulty !== 7) return;
      var k = t.generator + "|" + t.difficulty;
      cells[k] = (cells[k] || 0) + 1;
      if (cells[k] <= per) out.push(t);
    });
    return out;
  }

  function config() {
    var provider = selected("provider")[0];
    return { provider: provider, model: $("#model").value.trim() || (PROVIDERS[provider].placeholder || ""),
             key: $("#key").value.trim(), base: $("#base").value.trim(), blind: $("#blind").checked };
  }

  /* ---------- rendering ---------- */
  function pct(k, n) { return n ? Math.round(100 * k / n) + "%" : "–"; }

  function ciCell(k, n, color) {
    if (!n) return '<span class="ci-txt">not run on these tasks</span>';
    var w = G.wilson(k, n);
    return '<span class="ci" aria-hidden="true"><span class="track"></span><span class="range" style="left:' + (w[0] * 100) +
      "%;width:" + ((w[1] - w[0]) * 100) + "%;background:" + color + '"></span><span class="pt" style="left:' + (k / n * 100) +
      "%;background:" + color + '"></span></span><span class="ci-txt"><b>' + pct(k, n) + "</b> [" + Math.round(w[0] * 100) + "–" +
      Math.round(w[1] * 100) + "%] · " + k + "/" + n + "</span>";
  }

  function summarize(rows) {
    var ans = rows.filter(function (r) { return !r.error; });
    return { n: ans.length, k: ans.filter(function (r) { return r.correct; }).length, errors: rows.length - ans.length };
  }

  function renderSummary(cfg, tasks) {
    var rows = state.results, s = summarize(rows);
    var lat = rows.filter(function (r) { return !r.error; }).map(function (r) { return r.ms; });
    var mean = lat.length ? lat.reduce(function (a, b) { return a + b; }, 0) / lat.length / 1000 : 0;
    $("#f-acc").textContent = pct(s.k, s.n);
    $("#f-n").textContent = s.n + " / " + tasks.length;
    $("#f-err").textContent = s.errors;
    $("#f-lat").textContent = lat.length ? mean.toFixed(1) + " s" : "–";
    var done = {};
    rows.forEach(function (r) { if (!r.error) done[r.id] = r; });
    var mine = cfg.blind ? "Your model, image withheld" : "Your model";
    var body = '<tr><th scope="row"><span class="sw" style="background:var(--navy)"></span>' + esc(mine) +
      ' <small class="mono">' + esc(cfg.provider === "oracle" || cfg.provider === "random" ? PROVIDERS[cfg.provider].label : cfg.model) +
      "</small></th><td>" + ciCell(s.k, s.n, "var(--navy)") + "</td></tr>";
    state.data.models.forEach(function (m) {
      var k = 0, n = 0;
      tasks.forEach(function (t) {
        if (!done[t.id]) return;
        var p = t.preds[m.key];
        if (p) { n++; k += p.correct ? 1 : 0; }
      });
      body += '<tr><th scope="row"><span class="sw" style="background:' + m.color + '"></span>' + esc(m.short) +
        ' <small class="mono">' + esc(m.name) + "</small></th><td>" + ciCell(k, n, m.color) + "</td></tr>";
    });
    $("#cmp tbody").innerHTML = body;
    var gens = {};
    tasks.forEach(function (t) { if (done[t.id]) (gens[t.generator] = gens[t.generator] || []).push(t); });
    var gb = Object.keys(gens).sort().map(function (g) {
      var ts = gens[g], k = ts.filter(function (t) { return done[t.id].correct; }).length;
      var cells = state.data.models.map(function (m) {
        var kk = 0, nn = 0;
        ts.forEach(function (t) { var p = t.preds[m.key]; if (p) { nn++; kk += p.correct ? 1 : 0; } });
        return '<td class="num">' + (nn ? pct(kk, nn) + ' <small>(' + nn + ")</small>" : "–") + "</td>";
      }).join("");
      return '<tr><th scope="row">' + esc(g.replace("_", " ")) + '</th><td class="num"><b>' + pct(k, ts.length) +
        "</b> <small>(" + ts.length + ")</small></td>" + cells + "</tr>";
    }).join("");
    $("#bygen thead tr").innerHTML = "<th>Generator</th><th>Your model</th>" +
      state.data.models.map(function (m) { return "<th>" + esc(m.short) + "</th>"; }).join("");
    $("#bygen tbody").innerHTML = gb || '<tr><td colspan="5">No answers yet.</td></tr>';
    $("#dl").disabled = !rows.length;
  }

  function card(t, r) {
    var verdict = r.error ? '<span class="bad">' + BAD + " error</span>"
      : r.correct ? '<span class="ok">' + OK + " correct</span>" : '<span class="bad">' + BAD + " wrong</span>";
    return '<article class="card static' + (r.error || !r.correct ? " missed" : "") + '"><div class="thumb"><img src="' + esc(t.image) +
      '" alt="" loading="lazy" width="320" height="240"></div><div class="meta"><span class="mono">' + esc(t.id) + "</span><span>level " +
      t.difficulty + '</span></div><p class="q">' + esc(t.question) + '</p><p class="ans">Verified: <b>' + esc(t.answer) +
      "</b> · Model: <b>" + esc(r.error ? "–" : r.pred === null ? "unparseable" : r.pred) + "</b><br>" + verdict + "</p>" +
      (r.error ? '<p class="ans err">' + esc(r.error) + "</p>" : "") + "</article>";
  }

  function setStatus(msg, kind) {
    var el = $("#status");
    el.textContent = msg;
    el.className = "play-status" + (kind ? " " + kind : "");
  }

  /* ---------- run ---------- */
  function run() {
    var cfg = config(), P = PROVIDERS[cfg.provider];
    if (P.key === true && !cfg.key) { setStatus("Enter an API key for " + P.label + " first.", "warn"); $("#key").focus(); return; }
    if (P.model && !cfg.model) { setStatus("Enter a model id first.", "warn"); $("#model").focus(); return; }
    if (P.base && !cfg.base) { setStatus("Enter the endpoint's base URL first.", "warn"); $("#base").focus(); return; }
    if ($("#remember").checked && cfg.key) sessionStorage.setItem("vtf-key-" + cfg.provider, cfg.key);
    var tasks = pickTasks();
    if (!tasks.length) { setStatus("No tasks match: select at least one generator.", "warn"); return; }
    state.results = []; state.stop = false; state.running = true; state.cfg = cfg; state.tasks = tasks;
    $("#cards").innerHTML = "";
    $("#run").disabled = true; $("#stop").disabled = false;
    $("#results").hidden = false;
    renderSummary(cfg, tasks);
    var next = 0, active = 0, conc = cfg.provider === "oracle" || cfg.provider === "random" ? 8 : 4, fatal = null;
    var meter = $("#meter span");

    function finish() {
      state.running = false;
      $("#run").disabled = false; $("#stop").disabled = true;
      var s = summarize(state.results);
      if (fatal) setStatus("Stopped: " + fatal, "warn");
      else setStatus((state.stop ? "Stopped after " : "Done: ") + s.n + " answered, " + s.k + " correct (" + pct(s.k, s.n) + ")" +
        (s.errors ? ", " + s.errors + " errors" : "") + ".", s.errors ? "warn" : "ok");
    }

    function launch() {
      while (active < conc && next < tasks.length && !state.stop) {
        (function (t) {
          active++;
          var prompt = G.buildPrompt(t) + (cfg.blind ? G.BLIND_NOTE : ""), t0 = performance.now();
          var img = cfg.blind || cfg.provider === "oracle" || cfg.provider === "random" ? Promise.resolve(null) : imageB64(t.image);
          img.then(function (b64) { return withRetry(function () { return ask(cfg, t, prompt, b64); }, 3); })
            .then(function (raw) {
              var g = G.grade(t, raw);
              return { id: t.id, generator: t.generator, difficulty: t.difficulty, qtype: t.qtype, gold: t.answer, raw: raw, pred: g[1],
                       correct: g[0], error: null, ms: Math.round(performance.now() - t0) };
            }, function (e) {
              if (e.status === 401 || e.status === 403 || e.status === 404 || e instanceof TypeError) {
                fatal = e instanceof TypeError ? "the request was blocked (network or CORS). For a local server, allow this origin."
                  : e.message.slice(0, 200);
                state.stop = true;
              }
              return { id: t.id, generator: t.generator, difficulty: t.difficulty, qtype: t.qtype, gold: t.answer, raw: null, pred: null,
                       correct: false, error: e.message.slice(0, 200), ms: 0 };
            })
            .then(function (r) {
              state.results.push(r);
              $("#cards").insertAdjacentHTML("beforeend", card(t, r));
              meter.style.transform = "scaleX(" + (state.results.length / tasks.length) + ")";
              setStatus(state.results.length + " of " + tasks.length + " tasks…");
              renderSummary(cfg, tasks);
              active--;
              if ((next >= tasks.length || state.stop) && active === 0) finish();
              else launch();
            });
        })(tasks[next++]);
      }
    }
    setStatus("Running " + tasks.length + " tasks…");
    meter.style.transform = "scaleX(0)";
    launch();
  }

  function download() {
    var cfg = state.cfg || config();
    var lines = state.results.map(function (r) {
      return JSON.stringify(Object.assign({ model: cfg.provider + (cfg.model ? ":" + cfg.model : ""), blind: cfg.blind }, r));
    }).join("\n") + "\n";
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lines], { type: "application/x-ndjson" }));
    a.download = "vtf-playground-" + (cfg.model || cfg.provider).replace(/[^\w.-]+/g, "_") + ".jsonl";
    a.click();
  }

  function onProvider() {
    var p = selected("provider")[0], P = PROVIDERS[p];
    $("#row-model").hidden = !P.model;
    $("#row-key").hidden = !P.key;
    $("#row-base").hidden = !P.base;
    $("#model").placeholder = P.placeholder || "";
    $("#models").innerHTML = (P.models || []).map(function (m) { return '<option value="' + m + '">'; }).join("");
    $("#key").placeholder = P.key === "optional" ? "optional" : "paste your key";
    $("#key").value = sessionStorage.getItem("vtf-key-" + p) || "";
    $("#pnote").textContent = P.note;
  }

  function counts() {
    if (!state.data) return;
    var saved = selected("size")[0];
    ["hard", "49", "98", "all"].forEach(function (s) {
      document.querySelector('input[name="size"][value="' + s + '"]').checked = true;
      $("#c-" + s).textContent = pickTasks().length;
    });
    document.querySelector('input[name="size"][value="' + saved + '"]').checked = true;
  }

  fetch("data/tasks.json").then(function (r) { return r.json(); }).then(function (d) {
    state.data = d;
    var gens = {};
    d.tasks.forEach(function (t) { gens[t.generator] = (gens[t.generator] || 0) + 1; });
    $("#f-gens").innerHTML = Object.keys(gens).sort().map(function (g) {
      return '<label class="chip"><input type="checkbox" name="gen" value="' + g + '" checked><span>' + esc(g.replace("_", " ")) + "</span></label>";
    }).join("");
    document.querySelectorAll('input[name="gen"], input[name="size"]').forEach(function (i) { i.addEventListener("change", counts); });
    counts();
    $("#run").disabled = false;
    setStatus("Ready. Pick a model and press Run.");
  }).catch(function () { setStatus("Could not load data/tasks.json. Serve this folder over HTTP (python -m http.server).", "warn"); });

  document.querySelectorAll('input[name="provider"]').forEach(function (i) { i.addEventListener("change", onProvider); });
  $("#run").addEventListener("click", run);
  $("#stop").addEventListener("click", function () { state.stop = true; setStatus("Stopping after the calls in flight…"); });
  $("#dl").addEventListener("click", download);
  onProvider();
})();
