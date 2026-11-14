/* Latency Observatory: talks to the FastAPI endpoints and draws the ring, moons, charts and agent demo. */
(() => {
  "use strict";
  const CLASSES = ["fast", "medium", "slow"];
  const R = 170, CX = 230, CY = 230, CIRC = 2 * Math.PI * R;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const COL = { fast: "#9fc0ff", medium: "#f5c451", slow: "#e0803a" };

  const NAMES = {
    tool_name: "Which tool", prev_tool_name: "Previous tool", provider: "Provider", model: "Model",
    tool_index: "Position inside the round", calls_in_round: "Calls issued together", round_index: "Round number in the session",
    input_chars: "Size of the tool input", input_tokens_total: "Input tokens", prefix_tokens: "Prefix tokens",
    newly_append_tokens: "Newly appended tokens", output_tokens: "Output tokens", reasoning_tokens: "Reasoning tokens",
    cache_read_tokens: "Cache-read tokens", seconds_since_prev_call: "Gap to the previous call", hour: "Hour of the day",
    weekday: "Weekday", last_done_latency_ms: "Last finished call", secs_since_last_done: "Seconds since it finished",
    median_last5_done_ms: "Median of the last 5 finished", n_done_before: "Calls finished so far",
  };
  const friendly = (f) => NAMES[f] || f;
  const MORE = [
    ["tool_index", 1], ["round_index", 1], ["seconds_since_prev_call", 0.1], ["hour", 1], ["weekday", 1], ["input_tokens_total", 1],
    ["prefix_tokens", 1], ["newly_append_tokens", 1], ["output_tokens", 1], ["reasoning_tokens", 1], ["cache_read_tokens", 1],
  ];
  const PHASES = [
    { lit: 1.0, name: "Instant" }, { lit: 0.85, name: "Fast" }, { lit: 0.65, name: "Brisk" }, { lit: 0.5, name: "Medium" },
    { lit: 0.35, name: "Lingering" }, { lit: 0.2, name: "Slow" }, { lit: 0.08, name: "Very slow" }, { lit: 0.0, name: "Stalled" },
  ];

  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const pct = (v) => Math.round(v * 100) + "%";
  const fmtMs = (ms) => (ms < 1000 ? Math.round(ms) + " ms" : (ms < 10000 ? (ms / 1000).toFixed(1) : Math.round(ms / 1000)) + " s");
  const state = { meta: null, examples: [], model: "Gradient Boosting", current: 0, probs: null, token: 0, timer: null, edited: false };

  const fetchJson = (url) => fetch(url).then((r) => { if (!r.ok) throw new Error(url + " " + r.status); return r.json(); });
  const post = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .then((r) => { if (!r.ok) throw new Error("request failed (" + r.status + ")"); return r.json(); });
  const top = (p) => CLASSES.reduce((a, b) => (p[a] >= p[b] ? a : b));

  /* ---------- ring ---------- */
  function renderRing(p, trueClass, trueMs) {
    const g = $("segments");
    if (!g.children.length) {
      CLASSES.forEach((c) => {
        const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        circle.setAttribute("cx", CX); circle.setAttribute("cy", CY); circle.setAttribute("r", R);
        circle.setAttribute("class", "seg"); circle.setAttribute("stroke", COL[c]); circle.dataset.c = c;
        g.appendChild(circle);
      });
    }
    let start = 0;
    const gap = 0.012 * CIRC;
    CLASSES.forEach((c) => {
      const circle = g.querySelector(`[data-c="${c}"]`);
      const len = Math.max(0, p[c] * CIRC - gap);
      circle.style.strokeDasharray = `${len} ${CIRC}`;
      circle.style.transform = `rotate(${(-90 + (start / CIRC) * 360)}deg)`;
      circle.style.transformOrigin = `${CX}px ${CY}px`;
      start += p[c] * CIRC;
    });
    const t = top(p);
    let before = 0;
    for (const c of CLASSES) { if (c === t) break; before += p[c]; }
    const mid = (before + p[t] / 2) * 2 * Math.PI - Math.PI / 2;
    const head = $("head");
    head.setAttribute("cx", CX + R * Math.cos(mid)); head.setAttribute("cy", CY + R * Math.sin(mid)); head.setAttribute("opacity", 1);

    $("verdict").textContent = t;
    $("verdict").style.color = COL[t];
    $("confidence").textContent = pct(p[t]) + " sure, " + state.model;
    $("compare").innerHTML = "";
    if (trueClass) {
      const same = trueClass === t;
      $("compare").append("What really happened: ", Object.assign(el("b", null, trueClass + " (" + fmtMs(trueMs) + ")"), {}), same ? ", the model got it right" : ", the model missed");
    }
  }

  /* ---------- moons ---------- */
  function moonSvg(lit, uid) {
    const r = 44, c = 50, rx = r * Math.abs(2 * lit - 1);
    const half = `M ${c} ${c - r} A ${r} ${r} 0 0 1 ${c} ${c + r} Z`;
    const ell = `<ellipse cx="${c}" cy="${c}" rx="${rx}" ry="${r}" fill="${lit >= 0.5 ? "#fff" : "#000"}"/>`;
    return `<svg viewBox="0 0 100 100" aria-hidden="true">
      <defs><mask id="mm-${uid}"><rect width="100" height="100" fill="#000"/><path d="${half}" fill="#fff"/>${ell}</mask></defs>
      <circle cx="${c}" cy="${c}" r="${r}" fill="#0a0a12" stroke="rgba(245,196,81,0.28)" stroke-width="0.8"/>
      <g transform="translate(100 0) scale(-1 1)"><g mask="url(#mm-${uid})">
        <circle cx="${c}" cy="${c}" r="${r}" fill="url(#gold-disc)" filter="url(#glitter)"/>
      </g></g></svg>`;
  }

  function installSvgDefs() {
    const holder = document.createElement("div");
    holder.setAttribute("aria-hidden", "true");
    holder.style.cssText = "position:absolute;width:0;height:0;overflow:hidden";
    holder.innerHTML = `<svg width="0" height="0"><defs>
      <radialGradient id="gold-disc" cx="38%" cy="35%" r="75%">
        <stop offset="0" stop-color="#ffe9a8"/><stop offset="0.55" stop-color="#d9a441"/><stop offset="1" stop-color="#7a5514"/>
      </radialGradient>
      <filter id="glitter" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency="1.1" numOctaves="2" seed="4" result="n"/>
        <feColorMatrix in="n" type="matrix" values="0 0 0 0 1  0 0 0 0 0.92  0 0 0 0 0.6  0 0 0 2.2 -0.95" result="sp"/>
        <feComposite in="sp" in2="SourceGraphic" operator="in" result="spk"/>
        <feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="spk"/></feMerge>
      </filter></defs></svg>`;
    document.body.prepend(holder);
  }

  function renderMoons(p, trueClass) {
    const score = 0.5 * p.medium + p.slow;                 // 0 = surely fast, 1 = surely slow
    const now = Math.min(7, Math.max(0, Math.round(score * 7)));
    $("moons").innerHTML = PHASES.map((ph, i) =>
      `<div class="moon${i === now ? " is-now" : ""}"${i === now ? ' aria-current="true"' : ""}>${moonSvg(ph.lit, i)}<span>${ph.name}</span></div>`).join("");
    $("phase-text").textContent = `${state.model} puts this call in the “${PHASES[now].name}” phase: ${pct(p.fast)} fast, ${pct(p.medium)} medium, ${pct(p.slow)} slow.` +
      (trueClass ? ` What really happened was ${trueClass}.` : "");
  }

  /* ---------- the agent session behind the call ---------- */
  const classOf = (ms) => (ms < 100 ? "fast" : ms <= 1000 ? "medium" : "slow");
  function traceNode(b, small, cls) { const n = el("div", "node" + (cls ? " " + cls : "")); n.appendChild(el("b", null, b)); n.appendChild(el("span", null, small)); return n; }
  function renderTrace(inputs, p) {
    const claude = inputs.provider === "claude";
    $("provider-logo").style.setProperty("--icon", `url(https://cdn.jsdelivr.net/npm/simple-icons@13.21.0/icons/${claude ? "claude" : "openai"}.svg)`);
    const title = $("call-title"); title.textContent = "tool_call: " + inputs.tool_name;
    title.appendChild(el("small", null, `${claude ? "Claude Code" : "Codex"} · ${inputs.model} · round ${Math.round(inputs.round_index)} of the session`));
    const t = $("trace"); t.textContent = "";
    const link = (text) => t.appendChild(el("span", "link", text));
    if (inputs.last_done_latency_ms == null) {
      t.appendChild(traceNode("session start", "no call has finished yet"));
    } else {
      t.appendChild(traceNode(inputs.prev_tool_name === "none" ? "session start" : inputs.prev_tool_name, "previous tool"));
      link("→");
      t.appendChild(traceNode(fmtMs(inputs.last_done_latency_ms), "last finished call", classOf(inputs.last_done_latency_ms)));
      t.appendChild(traceNode(fmtMs(inputs.median_last5_done_ms), "median of last 5", classOf(inputs.median_last5_done_ms)));
    }
    link("→");
    t.appendChild(traceNode(inputs.tool_name, "this call, issued now", "now"));
    link("→");
    const best = top(p);
    t.appendChild(traceNode(best, `predicted, ${pct(p[best])} sure`, "answer " + best));
  }

  /* ---------- model bars ---------- */
  function renderBars(all) {
    const box = $("bars"); box.textContent = "";
    Object.keys(all).forEach((name) => {
      const p = all[name], t = top(p);
      const row = el("div", "bar-row" + (name === state.model ? " is-selected" : ""));
      row.appendChild(el("div", "bar-name", name));
      const stack = el("div", "stack");
      stack.setAttribute("role", "img");
      stack.setAttribute("aria-label", `${name}: fast ${pct(p.fast)}, medium ${pct(p.medium)}, slow ${pct(p.slow)}`);
      CLASSES.forEach((c) => { const s = el("span", c); s.style.flexGrow = Math.max(p[c], 0.001); stack.appendChild(s); });
      row.appendChild(stack);
      row.appendChild(el("div", "bar-value", t + " " + pct(p[t])));
      box.appendChild(row);
    });
  }

  /* ---------- what-if chart ---------- */
  const SVGNS = "http://www.w3.org/2000/svg";
  function node(tag, attrs, text) { const n = document.createElementNS(SVGNS, tag); Object.keys(attrs || {}).forEach((k) => n.setAttribute(k, attrs[k])); if (text != null) n.textContent = text; return n; }

  function drawWhatIf(data, inputs) {
    const g = $("whatif"); g.textContent = "";
    const L = 56, Rr = 20, T = 16, B = 46, W = 1000, H = 340, w = W - L - Rr, h = H - T - B;
    const X = (lv) => L + ((lv - 1) / 4) * w, Y = (p) => T + (1 - p) * h;
    [0, 0.25, 0.5, 0.75, 1].forEach((p) => {
      g.appendChild(node("line", { class: "grid-line", x1: L, x2: L + w, y1: Y(p), y2: Y(p) }));
      g.appendChild(node("text", { class: "axis-label", x: L - 10, y: Y(p) + 4, "text-anchor": "end" }, pct(p)));
    });
    [[1, "10 ms"], [2, "100 ms"], [3, "1 s"], [4, "10 s"], [5, "100 s"]].forEach(([v, label]) => {
      g.appendChild(node("line", { class: "grid-line", x1: X(v), x2: X(v), y1: T, y2: T + h }));
      g.appendChild(node("text", { class: "axis-label", x: X(v), y: H - 22, "text-anchor": "middle" }, label));
    });
    g.appendChild(node("text", { class: "axis-label", x: L + w / 2, y: H - 4, "text-anchor": "middle" }, "how long the last finished call took"));
    CLASSES.forEach((c) => {
      const pts = data.probabilities[c].map((p, i) => `${X(Math.log10(data.latency_ms[i])).toFixed(1)},${Y(p).toFixed(1)}`).join(" ");
      g.appendChild(node("polyline", { class: "line-" + c, points: pts }));
    });
    if (inputs.last_done_latency_ms != null) {
      const cx = X(Math.min(5, Math.max(1, Math.log10(inputs.last_done_latency_ms))));
      g.appendChild(node("line", { class: "line-set", x1: cx, x2: cx, y1: T, y2: T + h }));
    }
  }

  /* ---------- static sections ---------- */
  function renderResults(r) {
    const box = $("results"); box.textContent = "";
    function group(title, rows) {
      box.appendChild(el("p", "res-group", title));
      rows.forEach((row) => {
        const base = /majority|Tool name only/.test(row.Model);
        const line = el("div", "imp-row" + (base ? " base" : ""));
        line.appendChild(el("div", "imp-name", row.Model));
        const track = el("div", "imp-track"), fill = el("div", "imp-fill"); fill.dataset.w = row["Macro F1"]; track.appendChild(fill);
        line.appendChild(track); line.appendChild(el("div", "imp-val", row["Macro F1"].toFixed(3)));
        box.appendChild(line);
      });
    }
    group("Held-out sessions (" + state.meta.test_sessions + " sessions the models never saw): macro F1", r.test);
    group("Users the model has never seen: macro F1", r.unseen_users);
    group("Trained on the past, tested on the latest sessions: macro F1", r.time_split);
    const best = r.test.reduce((a, b) => (a["Macro F1"] >= b["Macro F1"] ? a : b));
    $("results-text").textContent = "Macro F1 averages the quality of the three classes (1.0 is perfect; always guessing one class scores about 0.18). Best model: " + best.Model + ".";
    growBars();
  }

  function renderAblation(rows) {
    $("ablation").textContent = "";
    rows.forEach((r) => {
      const line = el("div", "imp-row" + (/Only tool name/.test(r.Inputs) ? " base" : ""));
      line.appendChild(el("div", "imp-name", r.Inputs));
      const track = el("div", "imp-track"), fill = el("div", "imp-fill"); fill.dataset.w = r["Macro F1"]; track.appendChild(fill);
      line.appendChild(track); line.appendChild(el("div", "imp-val", r["Macro F1"].toFixed(3)));
      $("ablation").appendChild(line);
    });
    growBars();
  }

  function renderImportance(rows) {
    const topRows = rows.slice(0, 8);
    $("importance").textContent = "";
    topRows.forEach((r) => {
      const line = el("div", "imp-row");
      const name = el("div", "imp-name", friendly(r.feature)); name.appendChild(el("small", null, r.feature)); line.appendChild(name);
      const track = el("div", "imp-track"), fill = el("div", "imp-fill"); fill.dataset.w = r.importance / topRows[0].importance; track.appendChild(fill);
      line.appendChild(track); line.appendChild(el("div", "imp-val", r.importance.toFixed(3)));
      $("importance").appendChild(line);
    });
    growBars();
  }

  function growBars() {
    requestAnimationFrame(() => requestAnimationFrame(() => {
      document.querySelectorAll(".imp-fill").forEach((b) => { b.style.transform = `scaleX(${Math.min(1, b.dataset.w)})`; });
    }));
  }

  function renderFacts(f) {
    const items = [["Tool calls in the raw data", f.raw_calls.toLocaleString("en-US")], ["Calls after cleaning", f.clean_calls.toLocaleString("en-US")],
                   ["People (users)", f.users], ["Sessions", f.sessions.toLocaleString("en-US")], ["Tools in the cleaned data", f.tools],
                   ["Inputs per model", f.inputs]];
    $("facts").textContent = "";
    items.forEach(([k, v]) => { const d = el("div"); d.appendChild(el("dt", null, k)); d.appendChild(el("dd", null, String(v))); $("facts").appendChild(d); });
  }

  /* ---------- inputs <-> form ---------- */
  function fillSelect(select, values, selected) {
    select.textContent = "";
    const list = values.slice();
    if (selected != null && list.indexOf(selected) < 0) list.push(selected);
    list.forEach((v) => { const o = el("option", null, v); o.value = v; select.appendChild(o); });
    select.value = selected;
  }

  function readForm() {
    const v = {};
    ["tool_name", "prev_tool_name", "provider", "model"].forEach((k) => { v[k] = $("f-" + k).value; });
    ["input_chars", "calls_in_round", "n_done_before"].forEach((k) => { v[k] = Number($("f-" + k).value) || 0; });
    const none = $("f-none").checked;
    v.last_done_latency_ms = none ? null : Math.pow(10, Number($("f-last_done_latency_ms").value));
    v.median_last5_done_ms = none ? null : Math.pow(10, Number($("f-median_last5_done_ms").value));
    v.secs_since_last_done = none ? null : Number($("f-secs_since_last_done").value) || 0;
    if (none) v.n_done_before = 0;
    MORE.forEach(([k]) => { const raw = $("f-" + k).value; v[k] = raw === "" ? (k === "seconds_since_prev_call" ? null : 0) : Number(raw); });
    return v;
  }

  function writeForm(inputs) {
    fillSelect($("f-tool_name"), state.meta.tools, inputs.tool_name);
    fillSelect($("f-prev_tool_name"), ["none"].concat(state.meta.tools), inputs.prev_tool_name);
    fillSelect($("f-provider"), state.meta.providers, inputs.provider);
    fillSelect($("f-model"), state.meta.model_names, inputs.model);
    $("f-input_chars").value = Math.round(inputs.input_chars);
    $("f-calls_in_round").value = Math.round(inputs.calls_in_round);
    $("f-n_done_before").value = Math.round(inputs.n_done_before);
    const none = inputs.last_done_latency_ms == null;
    $("f-none").checked = none;
    const last = none ? 100 : inputs.last_done_latency_ms, med = none ? 100 : inputs.median_last5_done_ms;
    $("f-last_done_latency_ms").value = Math.log10(Math.max(last, 10)).toFixed(2);
    $("f-median_last5_done_ms").value = Math.log10(Math.max(med, 10)).toFixed(2);
    $("f-secs_since_last_done").value = none ? 0 : Number(inputs.secs_since_last_done).toFixed(1);
    MORE.forEach(([k]) => { const x = inputs[k]; $("f-" + k).value = x == null ? "" : x; });
    syncRecent();
  }

  function syncRecent() {
    const none = $("f-none").checked;
    ["f-last_done_latency_ms", "f-median_last5_done_ms", "f-secs_since_last_done", "f-n_done_before"].forEach((id) => { $(id).disabled = none; });
    $("o-last").textContent = none ? "-" : fmtMs(Math.pow(10, Number($("f-last_done_latency_ms").value)));
    $("o-med").textContent = none ? "-" : fmtMs(Math.pow(10, Number($("f-median_last5_done_ms").value)));
  }

  /* ---------- requests ---------- */
  function refresh() {
    const mine = ++state.token, inputs = readForm(), ex = state.examples[state.current];
    $("compare").textContent = "";
    post("/api/predict", { inputs }).then((res) => {
      if (mine !== state.token) return;
      state.probs = res.probabilities;
      const edited = state.edited;
      renderRing(res.probabilities[state.model], edited ? null : ex.true_class, ex.true_latency_ms);
      renderMoons(res.probabilities[state.model], edited ? null : ex.true_class);
      renderBars(res.probabilities);
      renderTrace(inputs, res.probabilities[state.model]);
      const notes = [];
      if (res.rare_names.length) notes.push("A rare tool name is grouped with the other rare ones.");
      if (res.outside_training_range.length) notes.push("Outside the range seen in training: " + res.outside_training_range.map(friendly).join(", ") + ".");
      if (new Set(Object.values(res.predicted)).size === 3) notes.push("The three models disagree completely: treat this with caution.");
      $("example-hint").textContent = (edited ? "Edited call. " : "") + "What really happened for the original call: " + ex.true_class + " (" + ex.true_latency_ms.toLocaleString() + " ms)." + (notes.length ? " " + notes.join(" ") : "");
    }).catch((e) => { $("compare").textContent = "Could not get a prediction: " + e.message; });
    post("/api/whatif", { inputs, model: state.model }).then((res) => { if (mine === state.token) drawWhatIf(res, inputs); }).catch(() => {});
  }
  const later = () => { state.edited = true; clearTimeout(state.timer); state.timer = setTimeout(refresh, 180); };

  function showExample(i) {
    state.current = i;
    state.edited = false;
    writeForm(state.examples[i].inputs);
    refresh();
  }

  /* ---------- agents orbiting the ring ---------- */
  function buildOrbit() {
    if (!window.agentIcons) return;
    window.agentIcons.then((list) => {
      const OR = 244, PR = 29;
      const planets = list.map((a, i) => {
        const ang = (i / list.length) * 2 * Math.PI - Math.PI / 2 + 0.5;
        const x = CX + OR * Math.cos(ang), y = CY + OR * Math.sin(ang);
        return `<g transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><title>${a.name}</title>
          <circle class="planet-disc" r="${PR}"/><g class="planet-logo"><path d="${a.d}" transform="translate(-13 -13) scale(1.08)"/></g></g>`;
      }).join("");
      $("gauge").insertAdjacentHTML("afterbegin", `<g class="orbit" aria-hidden="true"><circle class="orbit-track" cx="${CX}" cy="${CY}" r="${OR}"/>${planets}</g>`);
    });
  }

  /* ---------- AI agent demo ---------- */
  const sleep = (ms) => new Promise((r) => setTimeout(r, reduce ? 0 : ms));
  const pretty = (o) => JSON.stringify(o, null, 2);
  let agentBusy = false;

  function addMsg(kind, label, text, mono) {
    const log = $("agent-log");
    const empty = log.querySelector(".agent-empty");
    if (empty) empty.remove();
    const m = el("div", "msg " + kind);
    m.appendChild(el("small", null, label));
    if (mono) { const pre = el("pre", null, text); m.appendChild(pre); } else { m.appendChild(document.createTextNode(text)); }
    log.appendChild(m); log.scrollTop = log.scrollHeight;
    return m;
  }

  async function runTool(name, args) {
    const steps = document.querySelectorAll(".loop li");
    steps.forEach((li) => li.classList.remove("pulse")); steps[2].classList.add("pulse");
    addMsg("tool", "Tool call", `${name}(${pretty(args)})`, true);
    await sleep(500);
    const res = await post("/api/agent/call", { name, arguments: args });
    steps[3].classList.add("pulse");
    const shown = pretty(res.result);
    addMsg("tool", "Tool result", shown.length > 900 ? shown.slice(0, 900) + "\n…" : shown, true);
    await sleep(500);
    return res.result;
  }

  async function typeAnswer(text) {
    const m = addMsg("answer", "Answer", "");
    const span = el("span"); m.appendChild(span);
    if (reduce) { span.textContent = text; return; }
    m.classList.add("caret");
    for (const word of text.split(" ")) { span.textContent += (span.textContent ? " " : "") + word; $("agent-log").scrollTop = $("agent-log").scrollHeight; await sleep(35); }
    m.classList.remove("caret");
  }

  async function runAgent() {
    if (agentBusy || !state.examples.length) return;
    agentBusy = true; $("agent-run").disabled = true; $("agent-log").textContent = "";
    const steps = document.querySelectorAll(".loop li");
    const id = state.examples[state.current].id;
    try {
      steps[0].classList.add("pulse");
      if ($("agent-prompt").value === "brief") {
        addMsg("user", "You", `Should I wait for call #${id} or run it in the background?`); await sleep(600);
        steps.forEach((li) => li.classList.remove("pulse")); steps[1].classList.add("pulse");
        addMsg("think", "Agent thinks", "I need to know how fast this call will be, so I will call predict_tool_speed."); await sleep(700);
        const p = await runTool("predict_tool_speed", { example_id: id, model: state.model });
        if (p.error) { await typeAnswer(p.error); return; }
        addMsg("think", "Agent thinks", "Now I need advice, so I will call scheduling_advice."); await sleep(700);
        const a = await runTool("scheduling_advice", { example_id: id });
        steps.forEach((li) => li.classList.remove("pulse")); steps[4].classList.add("pulse");
        const votes = new Set(Object.values(p.all_models));
        let text = `Call #${id} (${p.tool}): ${p.model} says ${p.predicted_class} with ${pct(p.confidence)} confidence. ${a.advice} ${a.caution}`;
        if (votes.size === 3) text += " The three models disagree completely, so I would not rely on this one.";
        text += ` (For this real call, what happened was ${p.what_really_happened.class}, ${fmtMs(p.what_really_happened.latency_ms)}.)`;
        await typeAnswer(text);
      } else {
        addMsg("user", "You", "How accurate are your models?"); await sleep(600);
        steps.forEach((li) => li.classList.remove("pulse")); steps[1].classList.add("pulse");
        addMsg("think", "Agent thinks", "This is about model quality, so I will call compare_models."); await sleep(700);
        const c = await runTool("compare_models", {});
        steps.forEach((li) => li.classList.remove("pulse")); steps[4].classList.add("pulse");
        const best = c.results.reduce((a, b) => (a["Macro F1"] >= b["Macro F1"] ? a : b));
        const tool = c.results.find((r) => r.Model === "Tool name only");
        await typeAnswer(`On ${c.test_sessions} sessions the models never saw, the best is ${best.Model}: accuracy ${best.Accuracy.toFixed(3)}, macro F1 ${best["Macro F1"].toFixed(3)}. ` +
          `A model that knows only the tool name scores ${tool["Macro F1"].toFixed(3)}, so the extra inputs help. Treat every prediction as a hint, not a promise.`);
      }
    } catch (e) {
      addMsg("answer", "Answer", "The tool call failed. Check that the API is running.");
    } finally {
      document.querySelectorAll(".loop li").forEach((li) => li.classList.remove("pulse"));
      agentBusy = false; $("agent-run").disabled = false;
    }
  }

  /* ---------- start ---------- */
  async function init() {
    installSvgDefs();
    buildOrbit();
    let meta, examples;
    try { [meta, examples] = await Promise.all([fetchJson("/api/meta"), fetchJson("/api/examples")]); }
    catch (e) { $("compare").textContent = "The API is not running. Start it with: python -m uvicorn webapp.server:app"; return; }
    state.meta = meta; state.examples = examples;

    const sel = $("example");
    examples.forEach((e, i) => { const o = el("option", null, `#${e.id}  ${e.inputs.tool_name} (${e.inputs.provider})`); o.value = i; sel.appendChild(o); });
    const chips = $("model-chips");
    meta.models.forEach((name) => {
      const b = el("button", "chip", name); b.type = "button"; b.setAttribute("aria-pressed", name === state.model ? "true" : "false");
      b.addEventListener("click", () => { state.model = name; Array.prototype.forEach.call(chips.children, (c) => c.setAttribute("aria-pressed", c === b ? "true" : "false")); refresh(); });
      chips.appendChild(b);
    });
    const more = $("more");
    MORE.forEach(([k, step]) => {
      const f = el("div", "field"); const l = el("label", null, friendly(k)); l.htmlFor = "f-" + k;
      const input = el("input"); input.type = "number"; input.id = "f-" + k; input.min = 0; input.step = step; input.addEventListener("input", later);
      f.appendChild(l); f.appendChild(input); more.appendChild(f);
    });
    ["tool_name", "prev_tool_name", "provider", "model", "input_chars", "calls_in_round", "n_done_before", "secs_since_last_done"].forEach((k) => $("f-" + k).addEventListener("input", later));
    ["f-last_done_latency_ms", "f-median_last5_done_ms"].forEach((id) => $(id).addEventListener("input", () => { syncRecent(); later(); }));
    $("f-none").addEventListener("change", () => { syncRecent(); later(); });
    sel.addEventListener("change", () => showExample(Number(sel.value)));
    $("agent-run").addEventListener("click", runAgent);

    renderResults(meta.results); renderAblation(meta.results.ablation); renderImportance(meta.results.importance); renderFacts(meta.facts);
    fetchJson("/api/agent/tools").then((t) => { $("tool-schemas").textContent = JSON.stringify(t, null, 2); }).catch(() => {});
    showExample(0);
  }
  init();
})();
