/* Latency Observatory: talks to the FastAPI endpoints and draws the planets, bars and charts. */
(function () {
  "use strict";
  var CLASSES = ["fast", "medium", "slow"];
  var NUMERIC_MORE = [
    ["tool_index", "Position inside the round", 1, 0], ["round_index", "Round number in the session", 1, 0],
    ["seconds_since_prev_call", "Seconds since the previous call was issued", 0.1, 0], ["hour", "Hour of the day (0-23)", 1, 0],
    ["weekday", "Weekday (0 = Monday)", 1, 0], ["input_tokens_total", "Input tokens of the round", 1, 0],
    ["prefix_tokens", "Prefix (cached) tokens", 1, 0], ["newly_append_tokens", "Newly appended tokens", 1, 0],
    ["output_tokens", "Output tokens", 1, 0], ["reasoning_tokens", "Reasoning tokens (Codex)", 1, 0], ["cache_read_tokens", "Cache-read tokens (Claude)", 1, 0]
  ];
  var meta, examples, current = {}, model = "Gradient Boosting", timer = null, token = 0;

  function $(id) { return document.getElementById(id); }
  function fmtMs(ms) { return ms < 1000 ? Math.round(ms) + " ms" : (ms / 1000 < 10 ? (ms / 1000).toFixed(1) : Math.round(ms / 1000)) + " s"; }
  function pct(v) { return Math.round(v * 100) + "%"; }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }

  function get(url) { return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + " " + r.status); return r.json(); }); }
  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { if (!r.ok) throw new Error("request failed (" + r.status + ")"); return r.json(); });
  }

  function fillSelect(select, values, selected) {
    select.textContent = "";
    var list = values.slice();
    if (selected != null && list.indexOf(selected) < 0) list.push(selected);
    list.forEach(function (v) { var o = el("option", null, v); o.value = v; select.appendChild(o); });
    select.value = selected;
  }

  /* ---------- inputs <-> current state ---------- */
  function readForm() {
    var v = {};
    ["tool_name", "prev_tool_name", "provider", "model"].forEach(function (k) { v[k] = $("f-" + k).value; });
    ["input_chars", "calls_in_round", "n_done_before"].forEach(function (k) { v[k] = Number($("f-" + k).value) || 0; });
    var none = $("f-none").checked;
    v.last_done_latency_ms = none ? null : Math.pow(10, Number($("f-last_done_latency_ms").value));
    v.median_last5_done_ms = none ? null : Math.pow(10, Number($("f-median_last5_done_ms").value));
    v.secs_since_last_done = none ? null : Number($("f-secs_since_last_done").value) || 0;
    if (none) v.n_done_before = 0;
    NUMERIC_MORE.forEach(function (m) {
      var raw = $("f-" + m[0]).value;
      v[m[0]] = raw === "" ? (m[0] === "seconds_since_prev_call" ? null : 0) : Number(raw);
    });
    return v;
  }

  function writeForm(inputs) {
    fillSelect($("f-tool_name"), meta.tools, inputs.tool_name);
    fillSelect($("f-prev_tool_name"), ["none"].concat(meta.tools), inputs.prev_tool_name);
    fillSelect($("f-provider"), meta.providers, inputs.provider);
    fillSelect($("f-model"), meta.model_names, inputs.model);
    $("f-input_chars").value = Math.round(inputs.input_chars);
    $("f-calls_in_round").value = Math.round(inputs.calls_in_round);
    $("f-n_done_before").value = Math.round(inputs.n_done_before);
    var none = inputs.last_done_latency_ms == null;
    $("f-none").checked = none;
    var last = none ? 100 : inputs.last_done_latency_ms, med = none ? 100 : inputs.median_last5_done_ms;
    $("f-last_done_latency_ms").value = Math.log10(Math.max(last, 10)).toFixed(2);
    $("f-median_last5_done_ms").value = Math.log10(Math.max(med, 10)).toFixed(2);
    $("f-secs_since_last_done").value = none ? 0 : Number(inputs.secs_since_last_done).toFixed(1);
    NUMERIC_MORE.forEach(function (m) { var x = inputs[m[0]]; $("f-" + m[0]).value = x == null ? "" : x; });
    syncRecent();
  }

  function syncRecent() {
    var none = $("f-none").checked;
    ["f-last_done_latency_ms", "f-median_last5_done_ms", "f-secs_since_last_done", "f-n_done_before"].forEach(function (id) { $(id).disabled = none; });
    $("o-last").textContent = none ? "-" : fmtMs(Math.pow(10, Number($("f-last_done_latency_ms").value)));
    $("o-med").textContent = none ? "-" : fmtMs(Math.pow(10, Number($("f-median_last5_done_ms").value)));
  }

  /* ---------- drawing ---------- */
  function drawPlanets(p, top) {
    CLASSES.forEach(function (c) {
      var planet = $("planet-" + c), v = p[c];
      var scale = (64 + v * 130) / 150;
      planet.style.setProperty("--s", scale.toFixed(3));
      planet.style.setProperty("--glow", (0.15 + v * 1.1).toFixed(2));
      planet.classList.toggle("top", c === top);
      planet.setAttribute("title", c + ": " + pct(v));
    });
    var verdict = $("verdict");
    verdict.textContent = top;
    verdict.className = "verdict " + top;
    $("confidence").textContent = pct(p[top]) + " sure, " + model;
  }

  function drawBars(all) {
    var box = $("bars"); box.textContent = "";
    Object.keys(all).forEach(function (name) {
      var p = all[name], top = CLASSES.reduce(function (a, b) { return p[a] >= p[b] ? a : b; });
      var row = el("div", "bar-row");
      var label = el("div", "name"); label.appendChild(el("b", null, name)); label.appendChild(el("span", null, top + " " + pct(p[top])));
      var stack = el("div", "stack");
      stack.setAttribute("role", "img");
      stack.setAttribute("aria-label", name + ": fast " + pct(p.fast) + ", medium " + pct(p.medium) + ", slow " + pct(p.slow));
      CLASSES.forEach(function (c) { var s = el("span", c); s.style.width = (p[c] * 100) + "%"; stack.appendChild(s); });
      row.appendChild(label); row.appendChild(stack); box.appendChild(row);
    });
  }

  var SVG = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, text) { var e = document.createElementNS(SVG, tag); Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); }); if (text != null) e.textContent = text; return e; }
  var COL = { fast: "#62d4ff", medium: "#f5c451", slow: "#ff6b5b" };

  function drawWhatIf(data, current) {
    var g = $("whatif"); g.textContent = "";
    var L = 56, R = 20, T = 16, B = 44, w = 1000 - L - R, h = 320 - T - B;
    var xs = data.latency_ms.map(function (v) { return Math.log10(v); });
    function X(lv) { return L + (lv - 1) / 4 * w; }
    function Y(p) { return T + (1 - p) * h; }
    [0, 0.25, 0.5, 0.75, 1].forEach(function (p) {
      g.appendChild(svg("line", { x1: L, x2: L + w, y1: Y(p), y2: Y(p), stroke: "rgba(160,175,255,.18)" }));
      g.appendChild(svg("text", { x: L - 8, y: Y(p) + 4, "text-anchor": "end", fill: "#a9b3dd", "font-size": 13 }, pct(p)));
    });
    [[1, "10 ms"], [2, "100 ms"], [3, "1 s"], [4, "10 s"], [5, "100 s"]].forEach(function (t) {
      g.appendChild(svg("text", { x: X(t[0]), y: 320 - 14, "text-anchor": "middle", fill: "#a9b3dd", "font-size": 13 }, t[1]));
      g.appendChild(svg("line", { x1: X(t[0]), x2: X(t[0]), y1: T, y2: T + h, stroke: "rgba(160,175,255,.10)" }));
    });
    CLASSES.forEach(function (c) {
      var pts = data.probabilities[c].map(function (p, i) { return X(xs[i]).toFixed(1) + "," + Y(p).toFixed(1); }).join(" ");
      g.appendChild(svg("polyline", { points: pts, fill: "none", stroke: COL[c], "stroke-width": 3, "stroke-linejoin": "round" }));
    });
    if (current.last_done_latency_ms != null) {
      var cx = X(Math.min(5, Math.max(1, Math.log10(current.last_done_latency_ms))));
      g.appendChild(svg("line", { x1: cx, x2: cx, y1: T, y2: T + h, stroke: "#ffffff", "stroke-dasharray": "5 5", opacity: 0.7 }));
      g.appendChild(svg("text", { x: cx + 6, y: T + 14, fill: "#ffffff", "font-size": 13 }, "set above"));
    }
  }

  function drawResults(r) {
    var box = $("results"); box.textContent = "";
    function group(title, rows, key) {
      box.appendChild(el("div", "res-group", title));
      rows.forEach(function (row) {
        var base = /majority|Tool name only/.test(row.Model);
        var line = el("div", "res-row" + (base ? " base" : ""));
        line.appendChild(el("span", null, row.Model));
        var track = el("div", "track"), fill = el("div", "fill"); fill.style.width = (row[key] * 100) + "%"; track.appendChild(fill);
        line.appendChild(track); line.appendChild(el("span", "num", row[key].toFixed(3)));
        box.appendChild(line);
      });
    }
    group("Held-out sessions (" + meta.test_sessions + " sessions): macro F1", r.test, "Macro F1");
    group("Users the model has never seen: macro F1", r.unseen_users, "Macro F1");
    group("Trained on the past, tested on the latest sessions: macro F1", r.time_split, "Macro F1");
    var best = r.test.reduce(function (a, b) { return a["Macro F1"] >= b["Macro F1"] ? a : b; });
    $("results-text").textContent = "Macro F1 averages the quality of the three classes (1.0 is perfect; always guessing one class scores about 0.18). Best model: " + best.Model + ".";
    var ab = $("ablation"); ab.textContent = "";
    r.ablation.forEach(function (row) {
      var line = el("div", "res-row" + (/Only tool name/.test(row.Inputs) ? " base" : ""));
      line.appendChild(el("span", null, row.Inputs));
      var track = el("div", "track"), fill = el("div", "fill"); fill.style.width = (row["Macro F1"] * 100) + "%"; track.appendChild(fill);
      line.appendChild(track); line.appendChild(el("span", "num", row["Macro F1"].toFixed(3)));
      ab.appendChild(line);
    });
  }

  /* ---------- requests ---------- */
  function refresh() {
    var mine = ++token, inputs = readForm();
    $("notes").textContent = "";
    post("/api/predict", { inputs: inputs }).then(function (res) {
      if (mine !== token) return;
      drawPlanets(res.probabilities[model], res.predicted[model]);
      drawBars(res.probabilities);
      var notes = [];
      if (res.rare_names.length) notes.push("A rare tool name is grouped with the other rare ones.");
      if (res.outside_training_range.length) notes.push("Outside the range seen in training: " + res.outside_training_range.join(", ") + ".");
      var kinds = {}; Object.keys(res.predicted).forEach(function (n) { kinds[res.predicted[n]] = 1; });
      if (Object.keys(kinds).length === 3) notes.push("The three models disagree completely: treat this with caution.");
      $("notes").textContent = notes.join(" ");
    }).catch(function (e) { $("notes").textContent = "Could not get a prediction: " + e.message; });
    post("/api/whatif", { inputs: inputs, model: model }).then(function (res) { if (mine === token) drawWhatIf(res, inputs); }).catch(function () {});
  }
  function later() { clearTimeout(timer); timer = setTimeout(refresh, 180); }

  function showExample(i) {
    var e = examples[i];
    writeForm(e.inputs);
    $("truth").textContent = "What really happened: this call took " + e.true_latency_ms.toLocaleString() + " ms, which is " + e.true_class + ".";
    refresh();
  }

  function init() {
    Promise.all([get("/api/meta"), get("/api/examples")]).then(function (res) {
      meta = res[0]; examples = res[1];
      var sel = $("example");
      examples.forEach(function (e, i) {
        var o = el("option", null, "#" + e.id + "  " + e.inputs.tool_name + " (" + e.inputs.provider + ")"); o.value = i; sel.appendChild(o);
      });
      var chips = $("model-chips");
      meta.models.forEach(function (name) {
        var b = el("button", "chip", name); b.type = "button"; b.setAttribute("aria-pressed", name === model ? "true" : "false");
        b.addEventListener("click", function () {
          model = name; Array.prototype.forEach.call(chips.children, function (c) { c.setAttribute("aria-pressed", c === b ? "true" : "false"); }); refresh();
        });
        chips.appendChild(b);
      });
      var more = $("more");
      NUMERIC_MORE.forEach(function (m) {
        var label = el("label", null, m[1]); var input = el("input"); input.type = "number"; input.id = "f-" + m[0]; input.min = 0; input.step = m[2];
        label.appendChild(input); more.appendChild(label); input.addEventListener("input", later);
      });
      ["tool_name", "prev_tool_name", "provider", "model", "input_chars", "calls_in_round", "n_done_before", "secs_since_last_done"].forEach(function (k) { $("f-" + k).addEventListener("input", later); });
      ["f-last_done_latency_ms", "f-median_last5_done_ms"].forEach(function (id) { $(id).addEventListener("input", function () { syncRecent(); later(); }); });
      $("f-none").addEventListener("change", function () { syncRecent(); later(); });
      sel.addEventListener("change", function () { showExample(Number(sel.value)); });
      drawResults(meta.results);
      showExample(0);
    }).catch(function (e) { $("notes").textContent = "Could not load the app data: " + e.message; });
  }
  init();
})();
