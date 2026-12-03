(function () {
"use strict";
var RANGES = ["1M", "3M", "6M", "1Y", "5Y"];
var state = { builtDsl: 1, view: "overview", symbol: null, range: "6M", chart: null, portfolio: null, watch: [], req: 0, chat: [], asking: false };
var $ = function (id) { return document.getElementById(id); };

function el(tag, props) {
  var node = document.createElement(tag);
  if (props) Object.keys(props).forEach(function (k) {
    var v = props[k];
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.indexOf("on") === 0) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  });
  for (var i = 2; i < arguments.length; i++) {
    [].concat(arguments[i]).forEach(function (kid) { if (kid != null) node.append(kid); });
  }
  return node;
}
function svgEl(tag, attrs) {
  var node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
  return node;
}
function money(x, d) {
  if (x == null) return "-";
  d = d == null ? 2 : d;
  return "$" + Number(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
}
function signedMoney(x) { return x == null ? "-" : (x > 0 ? "+" : x < 0 ? "-" : "") + money(Math.abs(x)); }
function pct(x) { return x == null ? "-" : (x > 0 ? "+" : "") + Number(x).toFixed(2) + "%"; }
function num(x, d) { return x == null ? "-" : Number(x).toFixed(d == null ? 2 : d); }
function tone(x) { return x > 0 ? "up" : x < 0 ? "down" : ""; }

function api(url, options) {
  return fetch(url, options).then(function (r) {
    return r.json().catch(function () { return { error: "Unexpected server response" }; }).then(function (data) {
      if (!r.ok && !data.error) data.error = "Request failed (" + r.status + ")";
      return data;
    });
  }).catch(function (e) { return { error: "Network error: " + e.message }; });
}
function post(url, body, method) {
  return api(url, { method: method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
}
var toastTimer = null;
function toast(msg, kind) {
  var t = $("toast");
  t.textContent = msg; t.className = "toast " + (kind || ""); t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function () { t.hidden = true; }, 4500);
}

/* ---------------------------------------------------------------- navigation */
function show(view) {
  state.view = view;
  [].forEach.call(document.querySelectorAll(".view"), function (v) { v.hidden = v.id !== "view-" + view; });
  [].forEach.call(document.querySelectorAll("#nav button"), function (b) {
    b.classList.toggle("active", b.dataset.view === view);
  });
  if (view === "overview") loadOverview();
  if (view === "portfolio") loadPortfolio();
}

/* ------------------------------------------------------------------ AI analyst */
function addMessage(role, text, source) {
  var log = $("an-log");
  var kids = [el("div", { class: "bubble", text: text })];
  if (source) kids.push(el("div", { class: "src", text: source }));
  var msg = el.apply(null, ["div", { class: "msg " + role }].concat(kids));
  log.append(msg); log.scrollTop = log.scrollHeight;
  return msg;
}
function askAnalyst(question) {
  var q = (question || $("an-in").value).trim(); if (!q || state.asking) return;
  state.asking = true; $("an-go").disabled = true; $("an-in").value = "";
  addMessage("user", q);
  var pending = addMessage("bot pending", "Looking at your portfolio and the market...");
  post("/api/analyst/ask", { question: q, history: state.chat.slice(-6) }).then(function (d) {
    pending.remove();
    state.asking = false; $("an-go").disabled = false;
    if (d.error) { addMessage("bot", d.error); return; }
    var label = d.source === "claude" ? "answered by Claude" : "built-in analyst";
    addMessage("bot", d.answer, label + (d.notice ? " | " + d.notice : ""));
    $("an-engine").textContent = d.source === "claude" ? "Claude" : "built-in analyst";
    state.chat.push({ role: "user", content: q }, { role: "assistant", content: d.answer });
    $("an-in").focus();
  }).catch(function () {
    pending.remove(); state.asking = false; $("an-go").disabled = false;
    addMessage("bot", "I could not reach the server. Check that the app is still running and try again.");
  });
}
function clearChat() {
  state.chat = [];
  var log = $("an-log");
  while (log.children.length > 1) log.lastChild.remove();
}

/* ------------------------------------------------------------ DSL Racket Builder */
function buildDsl() {
  var q = $("db-in").value.trim(); if (!q) return;
  $("db-go").disabled = true;
  post("/api/agents/dsl-builder", { request: q }).then(function (d) {
    $("db-go").disabled = false;
    if (d.error) { toast(d.error, "bad"); $("db-out").hidden = true; return; }
    $("db-out").hidden = false;
    state.builtDsl = d.dsl;
    $("db-code").textContent = d.expression;
    $("db-run").textContent = d.dsl === 2 ? "Run in Screening rules (DSL_2)" : "Run in Analyst console (DSL_1)";
    $("db-source").textContent = d.source === "claude" ? "written by Claude" : "built-in rules";
    var steps = $("db-steps"); steps.replaceChildren();
    d.steps.forEach(function (s) { if (s.why) steps.append(el("div", { class: "step" }, el("code", { text: s.code }), el("span", { class: "sub", text: s.why }))); });
    $("db-notes").textContent = d.notes.join(" ");
  });
}
function runBuilt() {
  if (state.builtDsl === 2) { $("rules-in").value = $("db-code").textContent; show("console"); runRules(); }
  else { $("dsl-in").value = $("db-code").textContent; show("console"); runDsl(); }
}

/* ------------------------------------------------------------------ overview */
function loadOverview() { return Promise.all([loadPortfolio(), loadWatchlist()]); }

function loadPortfolio() {
  return api("/api/portfolio").then(function (p) {
    if (p.error) { toast(p.error, "bad"); return; }
    state.portfolio = p;
    renderKpis(p); renderAlloc(p); renderPositions(p); renderTrades(p.trades); renderActivity(p.activity || []); updateTicket();
  });
}
function kpi(label, value, sub, cls) {
  return el("div", { class: "kpi" }, el("div", { class: "label", text: label }),
    el("div", { class: "value " + (cls || ""), text: value }), el("div", { class: "sub " + (cls || ""), text: sub || "" }));
}
function renderKpis(p) {
  var total = p.unrealized + p.realized;
  $("kpis").replaceChildren(
    kpi("Net worth", money(p.net_worth), "Started with " + money(p.starting_cash, 0)),
    kpi("Cash", money(p.cash), p.cash_weight.toFixed(1) + "% of net worth"),
    kpi("Today's P/L", signedMoney(p.daily_gain), "On current holdings", tone(p.daily_gain)),
    kpi("Total P/L", signedMoney(total), "Open " + signedMoney(p.unrealized) + " | Closed " + signedMoney(p.realized), tone(total))
  );
}
function loadDemo() {
  post("/api/demo-portfolio").then(function (d) {
    if (d.error) toast(d.error, "bad"); else { toast("Demo portfolio loaded", "good"); loadOverview(); }
  });
}
function renderAlloc(p) {
  var box = $("alloc"); box.replaceChildren();
  var items = p.positions.map(function (s) { return [s.symbol, s.weight]; }).concat([["Cash", p.cash_weight]]);
  items.forEach(function (it) {
    var fill = el("i"); fill.style.width = Math.min(100, it[1]) + "%";
    if (it[0] === "Cash") fill.style.background = "var(--muted)";
    box.append(el("div", { class: "alloc" }, el("b", { text: it[0] }), el("div", { class: "bar" }, fill),
      el("span", { class: "sub", text: it[1].toFixed(1) + "%" })));
  });
  renderDonut(items);
  if (!p.trade_count) {
    box.append(el("div", { class: "note", text: "No trades yet. Open any stock to place a paper order, or start with a sample portfolio." }),
      el("button", { class: "btn ghost", style: "margin-top:10px", text: "Load demo portfolio", onclick: loadDemo }));
  }
}
var DONUT_COLORS = ["#4f8cff", "#35d39a", "#f5b942", "#b58cff", "#ff6b78", "#5ad1e6", "#e68a4f", "#8fd14f"];
function renderDonut(items) {
  var box = $("donut"); box.replaceChildren();
  var svg = svgEl("svg", { viewBox: "0 0 120 120", role: "img", "aria-label": "Portfolio allocation donut chart" });
  var r = 46, circ = 2 * Math.PI * r, offset = 0;
  svg.append(svgEl("circle", { cx: "60", cy: "60", r: String(r), fill: "none", stroke: "#17233e", "stroke-width": "16" }));
  items.forEach(function (it, i) {
    var len = Math.max(0, Math.min(100, it[1])) / 100 * circ;
    if (len <= 0) return;
    svg.append(svgEl("circle", { cx: "60", cy: "60", r: String(r), fill: "none", "stroke-width": "16",
      stroke: it[0] === "Cash" ? "#93a3c2" : DONUT_COLORS[i % DONUT_COLORS.length],
      "stroke-dasharray": len.toFixed(2) + " " + (circ - len).toFixed(2),
      "stroke-dashoffset": (-offset).toFixed(2), transform: "rotate(-90 60 60)" }));
    offset += len;
  });
  var label = svgEl("text", { x: "60", y: "58", "text-anchor": "middle", "font-size": "11", "font-weight": "700" });
  label.textContent = items.length > 1 ? (items.length - 1) + " holdings" : "All cash";
  var sub = svgEl("text", { x: "60", y: "72", "text-anchor": "middle", "font-size": "7", fill: "#93a3c2" });
  sub.textContent = "net worth split";
  svg.append(label, sub);
  box.append(svg);
}
function moverRow(r) {
  return el("div", { class: "mover", onclick: function () { openSymbol(r.symbol); } },
    el("div", { class: "meta" }, el("b", { text: r.symbol }), el("span", { class: "sub", text: r.price == null ? "n/a" : money(r.price) })),
    sparkline(r.closes),
    el("div", { class: "right " + tone(r["return"]), text: pct(r["return"]) }));
}
function renderMovers(rows) {
  var ranked = rows.filter(function (r) { return r["return"] != null; })
    .sort(function (a, b) { return b["return"] - a["return"]; });
  var up = $("movers-up"), down = $("movers-down"), perf = $("perf");
  up.replaceChildren(); down.replaceChildren(); perf.replaceChildren();
  if (!ranked.length) { [up, down, perf].forEach(function (b) { b.append(el("div", { class: "note", text: "No data yet." })); }); return; }
  ranked.slice(0, 3).forEach(function (r) { up.append(moverRow(r)); });
  ranked.slice(-3).reverse().forEach(function (r) { down.append(moverRow(r)); });
  var biggest = Math.max.apply(null, ranked.map(function (r) { return Math.abs(r["return"]); })) || 1;
  ranked.forEach(function (r) {
    var w = Math.abs(r["return"]) / biggest * 50, bar = el("i");
    bar.style.width = w.toFixed(1) + "%";
    bar.style.left = r["return"] >= 0 ? "50%" : (50 - w).toFixed(1) + "%";
    bar.style.background = r["return"] >= 0 ? "var(--up)" : "var(--down)";
    perf.append(el("div", { class: "perf-row" }, el("b", { text: r.symbol }), el("div", { class: "perf-track" }, bar),
      el("span", { class: tone(r["return"]), text: pct(r["return"]) })));
  });
}
function loadWatchlist() {
  return api("/api/watchlist").then(function (d) {
    var body = $("watch-body"); body.replaceChildren();
    if (d.error) { body.append(el("tr", null, el("td", { colspan: "6", class: "sub", text: d.error }))); return; }
    state.watch = d.rows.map(function (r) { return r.symbol; });
    renderMovers(d.rows);
    if (!d.rows.length) body.append(el("tr", null, el("td", { colspan: "6", class: "sub", text: "Your watchlist is empty. Search for a ticker to add one." })));
    d.rows.forEach(function (r) {
      var rm = el("button", { class: "btn ghost tiny", text: "Remove", "aria-label": "Remove " + r.symbol,
        onclick: function (ev) { ev.stopPropagation(); removeWatch(r.symbol); } });
      var row = el("tr", { class: "click", onclick: function () { openSymbol(r.symbol); } },
        el("td", null, el("b", { text: r.symbol }), r.live ? "" : el("span", { class: "sub", text: " (sample)" })),
        el("td", { text: r.price == null ? "n/a" : money(r.price) }),
        el("td", { class: tone(r.daily_change), text: r.daily_change == null ? "-" : pct(r.daily_change) }),
        el("td", { class: tone(r["return"]), text: r["return"] == null ? "-" : pct(r["return"]) }),
        el("td", null, sparkline(r.closes)), el("td", null, rm));
      body.append(row);
    });
  });
}
function sparkline(closes) {
  var svg = svgEl("svg", { width: "90", height: "26", viewBox: "0 0 90 26" });
  if (!closes || closes.length < 2) return svg;
  var lo = Math.min.apply(null, closes), hi = Math.max.apply(null, closes), span = hi - lo || 1;
  var pts = closes.map(function (c, i) {
    return (i / (closes.length - 1) * 88 + 1).toFixed(1) + "," + (24 - (c - lo) / span * 22).toFixed(1);
  }).join(" ");
  svg.append(svgEl("polyline", { points: pts, fill: "none", "stroke-width": "1.6",
    stroke: closes[closes.length - 1] >= closes[0] ? "#35d39a" : "#ff6b78" }));
  return svg;
}
function removeWatch(symbol) {
  post("/api/watchlist/" + encodeURIComponent(symbol), null, "DELETE").then(function (d) {
    if (d.error) toast(d.error, "bad"); else { toast(symbol + " removed from watchlist"); loadWatchlist(); updateWatchButton(); }
  });
}

/* ----------------------------------------------------------------- portfolio */
function renderPositions(p) {
  $("p-sub").textContent = p.positions.length ? p.positions.length + " open position(s). Cash " + money(p.cash) + ". Calculated by: " + (p.engine === "java" ? "Java" : "Python fallback (Java not found)") + "."
    : "No open positions yet. Open a stock, place a paper order, or load the demo portfolio.";
  $("demo-btn").hidden = p.trade_count > 0;
  var body = $("pos-body"); body.replaceChildren();
  p.positions.forEach(function (s) {
    body.append(el("tr", { class: "click", onclick: function () { openSymbol(s.symbol); } },
      el("td", null, el("b", { text: s.symbol }), s.live ? "" : el("span", { class: "sub", text: " (no quote)" })),
      el("td", { text: String(s.shares) }), el("td", { text: money(s.avg_cost) }), el("td", { text: money(s.price) }),
      el("td", { text: money(s.value) }), el("td", { class: tone(s.unrealized), text: signedMoney(s.unrealized) }),
      el("td", { class: tone(s.unrealized_pct), text: pct(s.unrealized_pct) }), el("td", { text: s.weight.toFixed(1) + "%" })));
  });
}
function renderActivity(rows) {
  var body = $("activity-body"); body.replaceChildren();
  if (!rows.length) body.append(el("tr", null, el("td", { colspan: "5", class: "sub", text: "No trades yet." })));
  rows.forEach(function (r) {
    body.append(el("tr", null, el("td", { text: r.symbol }), el("td", { text: String(r.shares) }),
      el("td", { text: String(r.orders) }), el("td", { text: money(r.bought) }), el("td", { text: money(r.sold) })));
  });
}
function renderTrades(trades) {
  var body = $("trade-body"); body.replaceChildren();
  if (!trades.length) body.append(el("tr", null, el("td", { colspan: "6", class: "sub", text: "No trades yet." })));
  trades.forEach(function (t) {
    body.append(el("tr", null, el("td", { text: t.ts }), el("td", { text: t.symbol }),
      el("td", { class: t.side === "BUY" ? "up" : "down", text: t.side }), el("td", { text: String(t.shares) }),
      el("td", { text: money(t.price) }), el("td", { text: money(t.shares * t.price) })));
  });
}

/* ------------------------------------------------------------------ research */
function openSymbol(raw) {
  var sym = String(raw || "").trim().toUpperCase();
  if (!sym) return;
  state.symbol = sym;
  show("research");
  $("r-empty").hidden = true; $("r-body").hidden = false;
  $("r-symbol").textContent = sym; $("r-sub").textContent = "Loading..."; $("r-price").textContent = ""; $("r-change").textContent = "";
  $("r-error").hidden = true; $("r-grid").hidden = false;
  loadChart(); loadAnalysis(); updateWatchButton(); updateTicket();
  if (!state.portfolio) loadPortfolio();
}
function buildRanges() {
  var box = $("ranges"); box.replaceChildren();
  RANGES.forEach(function (r) {
    box.append(el("button", { text: r, class: r === state.range ? "on" : "", onclick: function () {
      state.range = r; buildRanges(); if (state.symbol) loadChart();
    } }));
  });
}
function loadChart() {
  var token = ++state.req, sym = state.symbol;
  return api("/api/chart/" + encodeURIComponent(sym) + "?range=" + state.range).then(function (d) {
    if (token !== state.req) return;
    if (d.error) {
      $("r-grid").hidden = true; $("r-error").hidden = false; $("r-error").textContent = d.error;
      $("r-sub").textContent = "Could not load data"; return;
    }
    $("r-grid").hidden = false; $("r-error").hidden = true;
    state.chart = d; renderHeader(d); drawChart(d); renderStats(d); updateTicket();
  });
}
function renderHeader(d) {
  var s = d.stats;
  $("r-sub").textContent = "Data as of " + d.as_of + (d.stale ? " (stale: provider unreachable)" : " (delayed)");
  $("r-price").textContent = money(s.price);
  var c = $("r-change"); c.className = tone(s.change); c.textContent = signedMoney(s.change) + " (" + pct(s.change_pct) + ") today";
}
function renderStats(d) {
  var s = d.stats;
  var items = [["Range return", pct(s.period_return), tone(s.period_return)], ["High", money(s.high)], ["Low", money(s.low)],
    ["RSI (14)", num(s.rsi14, 1)], ["Volatility", s.volatility == null ? "-" : s.volatility.toFixed(1) + "%"],
    ["Max drawdown", s.max_drawdown == null ? "-" : s.max_drawdown.toFixed(1) + "%"],
    ["SMA 20", money(s.sma20)], ["SMA 50", money(s.sma50)], ["Avg volume", s.avg_volume == null ? "-" : s.avg_volume.toFixed(1) + "M"]];
  $("stats").replaceChildren.apply($("stats"), items.map(function (it) {
    return el("div", { class: "stat" }, el("span", { text: it[0] }), el("b", { class: it[2] || "", text: it[1] }));
  }));
  $("chart-note").textContent = "Daily closes" + (d.range === "5Y" ? " (weekly for 5Y)" : "") + ". SMA = simple moving average. Hover the chart for details.";
}

function drawChart(d) {
  var svg = $("chart"), tip = $("tip");
  svg.replaceChildren();
  var W = 900, H = 430, L = 8, R = 64, T = 12, PB = 300, VT = 326, VB = 408, n = d.closes.length;
  svg.setAttribute("viewBox", "0 0 " + W + " " + H);
  var showS20 = $("t-sma20").checked, showS50 = $("t-sma50").checked, showVol = $("t-vol").checked;
  var vals = d.closes.slice();
  if (showS20) vals = vals.concat(d.sma20.filter(function (v) { return v != null; }));
  if (showS50) vals = vals.concat(d.sma50.filter(function (v) { return v != null; }));
  var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), pad = (hi - lo) * 0.08 || 1;
  lo -= pad; hi += pad;
  var xs = function (i) { return L + (n === 1 ? 0 : i / (n - 1)) * (W - L - R); };
  var ys = function (v) { return T + (1 - (v - lo) / (hi - lo)) * (PB - T); };

  var defs = svgEl("defs"), grad = svgEl("linearGradient", { id: "g", x1: "0", y1: "0", x2: "0", y2: "1" });
  grad.append(svgEl("stop", { offset: "0", "stop-color": "#4f8cff", "stop-opacity": "0.35" }),
              svgEl("stop", { offset: "1", "stop-color": "#4f8cff", "stop-opacity": "0" }));
  defs.append(grad); svg.append(defs);

  for (var k = 0; k <= 4; k++) {
    var v = lo + (hi - lo) * k / 4, y = ys(v);
    svg.append(svgEl("line", { x1: L, x2: W - R, y1: y, y2: y, "class": "c-grid" }));
    var label = svgEl("text", { x: W - R + 6, y: y + 4, "class": "c-txt" }); label.textContent = v.toFixed(2); svg.append(label);
  }
  for (var j = 0; j <= 4; j++) {
    var idx = Math.round(j * (n - 1) / 4), tx = svgEl("text", { x: xs(idx), y: H - 8, "class": "c-txt",
      "text-anchor": j === 0 ? "start" : j === 4 ? "end" : "middle" });
    tx.textContent = d.dates[idx]; svg.append(tx);
  }
  var vmax = Math.max.apply(null, d.volumes);
  if (showVol && vmax > 0) {
    var bw = Math.max(1, (W - L - R) / n * 0.7);
    d.volumes.forEach(function (vol, i) {
      var h = vol / vmax * (VB - VT);
      svg.append(svgEl("rect", { x: xs(i) - bw / 2, y: VB - h, width: bw, height: h, "class": "c-vol" }));
    });
  }
  function path(series) {
    var out = "", pen = false;
    series.forEach(function (v, i) {
      if (v == null) { pen = false; return; }
      out += (pen ? "L" : "M") + xs(i).toFixed(1) + " " + ys(v).toFixed(1); pen = true;
    });
    return out;
  }
  svg.append(svgEl("path", { d: path(d.closes) + "L" + xs(n - 1).toFixed(1) + " " + PB + "L" + xs(0).toFixed(1) + " " + PB + "Z", fill: "url(#g)" }));
  if (showS20) svg.append(svgEl("path", { d: path(d.sma20), "class": "c-sma20" }));
  if (showS50) svg.append(svgEl("path", { d: path(d.sma50), "class": "c-sma50" }));
  svg.append(svgEl("path", { d: path(d.closes), "class": "c-line" }));

  var cross = svgEl("line", { "class": "c-cross", y1: T, y2: VB, x1: 0, x2: 0 }), dot = svgEl("circle", { r: 5, "class": "c-dot" });
  cross.style.display = "none"; dot.style.display = "none";
  var hit = svgEl("rect", { x: L, y: T, width: W - L - R, height: VB - T, fill: "transparent" });
  svg.append(cross, dot, hit);
  hit.addEventListener("pointermove", function (ev) {
    var box = svg.getBoundingClientRect();
    var px = (ev.clientX - box.left) / box.width * W;
    var i = Math.max(0, Math.min(n - 1, Math.round((px - L) / (W - L - R) * (n - 1))));
    cross.setAttribute("x1", xs(i)); cross.setAttribute("x2", xs(i)); cross.style.display = "";
    dot.setAttribute("cx", xs(i)); dot.setAttribute("cy", ys(d.closes[i])); dot.style.display = "";
    var lines = [el("b", { text: d.dates[i] }), el("div", { text: "Close " + money(d.closes[i]) })];
    if (d.sma20[i] != null) lines.push(el("div", { text: "SMA 20 " + money(d.sma20[i]) }));
    if (d.sma50[i] != null) lines.push(el("div", { text: "SMA 50 " + money(d.sma50[i]) }));
    if (d.volumes[i] > 0) lines.push(el("div", { text: "Volume " + d.volumes[i].toFixed(2) + "M" }));
    tip.replaceChildren.apply(tip, lines); tip.hidden = false;
    var left = xs(i) / W * box.width + 14;
    tip.style.left = Math.max(0, Math.min(box.width - 160, left)) + "px";
  });
  hit.addEventListener("pointerleave", function () { cross.style.display = "none"; dot.style.display = "none"; tip.hidden = true; });
}

function loadAnalysis() {
  var sym = state.symbol;
  $("signals").replaceChildren(); $("summary").textContent = "Analyzing..."; $("ai").replaceChildren();
  return api("/api/analysis/" + encodeURIComponent(sym)).then(function (d) {
    if (sym !== state.symbol) return;
    if (d.error) { $("summary").textContent = d.error; return; }
    $("signals").replaceChildren.apply($("signals"), d.signals.map(function (s) {
      return el("span", { class: "chip " + s.tone, text: s.label, title: s.text });
    }));
    $("summary").textContent = d.summary;
    var ai = $("ai"); ai.replaceChildren();
    if (d.ai.text) {
      ai.append(el("div", { class: "note", text: "AI commentary (" + d.ai.model + ")" }), el("div", { class: "ai-box", text: d.ai.text }));
    } else if (d.ai.error) {
      ai.append(el("div", { class: "note", text: d.ai.error + " Showing the rule-based analysis only." }));
    } else {
      ai.append(el("div", { class: "note", text: "Rule-based analysis. Set the ANTHROPIC_API_KEY environment variable to add AI commentary." }));
    }
  });
}

function updateWatchButton() {
  var b = $("r-watch"), inList = state.watch.indexOf(state.symbol) >= 0;
  b.textContent = inList ? "Remove from watchlist" : "+ Add to watchlist";
  b.onclick = function () {
    if (inList) { removeWatch(state.symbol); state.watch = state.watch.filter(function (s) { return s !== state.symbol; }); updateWatchButton(); return; }
    post("/api/watchlist", { symbol: state.symbol }).then(function (d) {
      if (d.error) toast(d.error, "bad"); else { toast(state.symbol + " added to watchlist", "good"); state.watch.push(state.symbol); updateWatchButton(); }
    });
  };
}
function updateTicket() {
  var p = state.portfolio, price = state.chart && state.chart.symbol === state.symbol ? state.chart.stats.price : null;
  if (!p || !state.symbol) return;
  var held = 0;
  p.positions.forEach(function (s) { if (s.symbol === state.symbol) held = s.shares; });
  $("ticket-info").textContent = "Cash " + money(p.cash) + " | You hold " + held + " share(s) of " + state.symbol;
  var shares = parseInt($("t-shares").value, 10);
  $("t-est").textContent = price && shares > 0 ? "Estimated " + (shares + " x " + money(price) + " = " + money(shares * price)) : "";
}
function placeOrder() {
  var btn = $("t-go"); btn.disabled = true;
  post("/api/trade", { symbol: state.symbol, side: $("t-side").value, shares: $("t-shares").value }).then(function (d) {
    btn.disabled = false;
    if (d.error) { toast(d.error, "bad"); return; }
    toast(d.trade.side + " " + d.trade.shares + " " + d.trade.symbol + " at " + money(d.trade.price), "good");
    loadPortfolio();
  });
}

/* ---------------------------------------------------------------- idea finder */
function runWorkflow() {
  var out = $("wf-out"), btn = $("wf-go");
  out.replaceChildren(el("div", { class: "card sub", text: "Running..." })); btn.disabled = true;
  post("/api/workflow", { budget: $("budget").value, price_max: $("price_max").value,
    return_min: $("return_min").value, volume_min: $("volume_min").value }).then(function (d) {
    btn.disabled = false; out.replaceChildren();
    if (d.error) { out.append(el("div", { class: "card", text: d.error })); return; }
    var card = el("div", { class: "card" });
    d.stages.forEach(function (st, i) {
      card.append(el("div", { class: "stage" }, el("div", { class: "n", text: String(i + 1) }),
        el("div", null, el("b", { text: st.title }), el("span", { class: "tag", text: st.paradigm + (st.engine ? " | " + st.engine : "") }),
          el("pre", { text: st.lines.join("\n") }))));
    });
    card.append(el("div", { class: "note", text: "Projections assume the last 30 days repeat, which rarely happens. Educational only, not advice." }));
    out.append(card);
  });
}

/* -------------------------------------------------------------------- console */
function runDsl() {
  api("/api/dsl", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ expression: $("dsl-in").value }) }).then(function (d) {
    $("dsl-out").textContent = d.error ? d.error : d.result;
    $("dsl-engine").textContent = d.engine ? "Evaluated by: " + (d.engine === "racket" ? "Racket" : "Python fallback (Racket not found)") : "";
  });
}

function runRules() {
  $("rules-go").disabled = true;
  api("/api/rules", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ program: $("rules-in").value }) }).then(function (d) {
    $("rules-go").disabled = false;
    $("rules-out").textContent = d.error ? d.error : d.result;
    $("rules-engine").textContent = d.engine ? "Evaluated by: " + (d.engine === "racket" ? "Racket (DSL_2.rkt)" : "Python fallback (Racket not found)") +
      " on " + d.data.length + " watchlist stocks" : "";
  });
}

/* --------------------------------------------------------------------- search */
var searchTimer = null, suggestions = [], suggestQuery = "";
function hideSuggest() { $("suggest").hidden = true; }
function onSearchInput() {
  clearTimeout(searchTimer);
  var q = $("q").value.trim();
  if (!q) { hideSuggest(); return; }
  searchTimer = setTimeout(function () {
    api("/api/search?q=" + encodeURIComponent(q)).then(function (d) {
      if ($("q").value.trim() !== q) return;
      suggestions = d.results || []; suggestQuery = q;
      var box = $("suggest"); box.replaceChildren();
      (d.results || []).forEach(function (r) {
        box.append(el("button", { onclick: function () { choose(r.symbol); } },
          el("span", { class: "sym", text: r.symbol }), el("span", { class: "nm", text: (r.name || "") + (r.exchange ? " | " + r.exchange : "") })));
      });
      box.hidden = !box.children.length;
    });
  }, 250);
}
function bestMatch(typed) {
  var upper = typed.toUpperCase();
  if (typed === suggestQuery && suggestions.length) {
    var real = suggestions.filter(function (r) { return !r.typed; });
    var exact = real.filter(function (r) { return r.symbol === upper; });
    return (exact[0] || real[0] || suggestions[0]).symbol;
  }
  return typed.split(/\s+/)[0];
}
function choose(sym) { $("q").value = ""; hideSuggest(); openSymbol(sym); }

/* ----------------------------------------------------------------------- init */
function init() {
  [].forEach.call(document.querySelectorAll("#nav button"), function (b) { b.addEventListener("click", function () { show(b.dataset.view); }); });
  buildRanges();
  ["t-sma20", "t-sma50", "t-vol"].forEach(function (id) {
    $(id).addEventListener("change", function () { if (state.chart) drawChart(state.chart); });
  });
  $("q").addEventListener("input", onSearchInput);
  $("q").addEventListener("keydown", function (ev) {
    if (ev.key === "Enter") { ev.preventDefault(); var typed = $("q").value.trim(); if (typed) choose(bestMatch(typed)); }
    if (ev.key === "Escape") hideSuggest();
  });
  document.addEventListener("click", function (ev) { if (!ev.target.closest(".search")) hideSuggest(); });
  $("t-shares").addEventListener("input", updateTicket);
  $("t-go").addEventListener("click", placeOrder);
  $("wf-go").addEventListener("click", runWorkflow);
  $("dsl-go").addEventListener("click", runDsl);
  [].forEach.call(document.querySelectorAll("[data-example]"), function (b) {
    b.addEventListener("click", function () { $("dsl-in").value = b.getAttribute("data-example"); runDsl(); });
  });
  $("demo-btn").addEventListener("click", loadDemo);
  $("rules-go").addEventListener("click", runRules);
  [].forEach.call(document.querySelectorAll("[data-rules-example]"), function (b) {
    b.addEventListener("click", function () { $("rules-in").value = b.getAttribute("data-rules-example"); runRules(); });
  });
  $("an-go").addEventListener("click", function () { askAnalyst(); });
  $("an-clear").addEventListener("click", clearChat);
  $("an-in").addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); askAnalyst(); } });
  [].forEach.call(document.querySelectorAll("[data-an-example]"), function (b) {
    b.addEventListener("click", function () { askAnalyst(b.getAttribute("data-an-example")); });
  });
  $("db-go").addEventListener("click", buildDsl);
  $("db-run").addEventListener("click", runBuilt);
  $("db-in").addEventListener("keydown", function (ev) { if (ev.key === "Enter") { ev.preventDefault(); buildDsl(); } });
  [].forEach.call(document.querySelectorAll("[data-agent-example]"), function (b) {
    b.addEventListener("click", function () { $("db-in").value = b.getAttribute("data-agent-example"); buildDsl(); });
  });
  [].forEach.call(document.querySelectorAll("[data-go]"), function (b) {
    b.addEventListener("click", function () {
      show(b.getAttribute("data-go"));
      var f = b.getAttribute("data-focus"); if (f) $(f).focus();
    });
  });
  api("/health").then(function (h) {
    var ok = h.status === "ok";
    $("status").replaceChildren(el("span", { class: "dot " + (ok ? "ok" : "bad") }),
      document.createTextNode(ok ? "System healthy | v" + h.version + " | AI: " + h.ai + " | Java " + (h.engines.java ? "on" : "off") + ", Racket " + (h.engines.racket ? "on" : "off") + ", SQL on" : "System problem"));
  });
  setInterval(function () { if (!document.hidden && state.view === "overview") loadOverview(); }, 60000);
  show("overview");
}
init();
})();
