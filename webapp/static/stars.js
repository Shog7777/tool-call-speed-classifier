/* Night sky: twinkling stars and words from the agent world drifting slowly past. Pure canvas, no libraries. */
(function () {
  var canvas = document.getElementById("sky");
  if (!canvas) return;
  var ctx = canvas.getContext("2d");
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var W = 0, H = 0, dpr = Math.min(window.devicePixelRatio || 1, 2);
  var stars = [], words = [];
  var WORDS = ["LLM", "Agent", "MCP", "Tool call", "Token", "Latency", "Trace", "Context", "Claude", "Codex", "Session", "Prompt"];
  var COLORS = ["#62d4ff", "#f5c451", "#ff6b5b", "#e8ecff"];

  function resize() {
    W = window.innerWidth; H = window.innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var n = Math.round((W * H) / 5200);
    stars = [];
    for (var i = 0; i < n; i++) {
      stars.push({ x: Math.random() * W, y: Math.random() * H, r: Math.random() * 1.3 + 0.2, p: Math.random() * Math.PI * 2,
                   s: 0.4 + Math.random() * 1.2, c: COLORS[Math.random() < 0.8 ? 3 : Math.floor(Math.random() * 3)] });
    }
    var m = Math.max(8, Math.round(W / 130));
    words = [];
    for (var j = 0; j < m; j++) {
      words.push({ t: WORDS[j % WORDS.length], x: Math.random() * W, y: Math.random() * H, v: 0.08 + Math.random() * 0.22,
                   size: 11 + Math.random() * 7, a: 0.10 + Math.random() * 0.14, c: COLORS[j % 3] });
    }
  }

  function draw(t) {
    ctx.clearRect(0, 0, W, H);
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i];
      var tw = reduced ? 0.8 : 0.55 + 0.45 * Math.sin(t / 700 * s.s + s.p);
      ctx.globalAlpha = tw;
      ctx.fillStyle = s.c;
      ctx.beginPath(); ctx.arc(s.x, s.y, s.r, 0, 6.2832); ctx.fill();
    }
    ctx.font = "500 12px 'Space Grotesk', sans-serif";
    for (var k = 0; k < words.length; k++) {
      var w = words[k];
      if (!reduced) { w.x += w.v; if (w.x > W + 120) { w.x = -140; w.y = Math.random() * H; } }
      ctx.globalAlpha = w.a;
      ctx.fillStyle = w.c;
      ctx.font = "500 " + w.size + "px 'Space Grotesk', sans-serif";
      ctx.fillText(w.t, w.x, w.y);
    }
    ctx.globalAlpha = 1;
    if (!reduced) requestAnimationFrame(draw);
  }

  window.addEventListener("resize", function () { resize(); if (reduced) draw(0); });
  resize();
  if (reduced) draw(0); else requestAnimationFrame(draw);
})();
