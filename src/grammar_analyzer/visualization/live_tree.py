"""Live parse-tree player: layout + a self-contained HTML/JS component.

`build_live_tree_html(payload)` takes the dictionary produced by
`events.build_ll1_events` and returns one HTML string. It is meant for
`streamlit.components.v1.html`, so Play / Pause / Stop / Replay / Previous /
Next / zoom / speed all run in the browser without re-running the Streamlit
script. Nothing is loaded from the internet.

Tree positions are computed once for the FINAL tree, so nodes never jump
around while the tree grows; nodes simply fade in when they are created.
"""

import json

NODE_HEIGHT = 38
H_GAP = 22
V_GAP = 84
PAD = 30


def _node_width(symbol):
    return max(54, len(str(symbol)) * 10 + 26)


def compute_layout(nodes):
    """Add x, y, w to every node; return the canvas size."""

    widths = {}

    def subtree_width(node_id):

        node = nodes[node_id]
        own = _node_width(node["sym"])

        if not node["children"]:
            widths[node_id] = own
            return own

        total = sum(subtree_width(c) for c in node["children"])
        total += H_GAP * (len(node["children"]) - 1)

        widths[node_id] = max(own, total)
        return widths[node_id]

    subtree_width(0)

    def place(node_id, left, depth):

        node = nodes[node_id]
        width = widths[node_id]

        node["x"] = left + width / 2
        node["y"] = PAD + NODE_HEIGHT / 2 + depth * V_GAP
        node["w"] = _node_width(node["sym"])

        if node["children"]:

            used = sum(widths[c] for c in node["children"])
            used += H_GAP * (len(node["children"]) - 1)

            child_left = left + (width - used) / 2

            for child in node["children"]:
                place(child, child_left, depth + 1)
                child_left += widths[child] + H_GAP

    place(0, PAD, 0)

    canvas_width = widths[0] + 2 * PAD
    canvas_height = max(n["y"] for n in nodes) + NODE_HEIGHT / 2 + PAD

    return canvas_width, canvas_height


def _json_for_script(data):
    """JSON that is safe to place inside a <script> element."""

    return (
        json.dumps(data, ensure_ascii=True)
        .replace("</", "<\\/")
        .replace("<!--", "<\\!--")
    )


def build_live_tree_html(payload, height=760):
    """Return the complete HTML document for the player."""

    nodes = payload["nodes"]
    dynamic = payload.get("mode") == "dynamic"

    if dynamic:
        # Positions depend on which nodes exist at each step, so the
        # browser computes them (see layoutDynamic in the script).
        canvas_width, canvas_height = 400, 200
    else:
        canvas_width, canvas_height = compute_layout(nodes)

    data = {
        "dynamic": dynamic,
        "bottom_up": bool(payload.get("bottom_up")),
        "labels": payload.get("labels") or {
            "stack_title": "Parser stack",
            "stack_hint": "Top of the stack is first.",
        },
        "tokens": payload["tokens"],
        "nodes": nodes,
        "events": payload["events"],
        "accepted": payload["accepted"],
        "width": canvas_width,
        "height": canvas_height,
        "node_height": NODE_HEIGHT,
    }

    return (
        _TEMPLATE
        .replace("/*__DATA__*/null", _json_for_script(data))
        .replace("__HEIGHT__", str(int(height)))
    )


_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root {
  --bg: #0a0f1e; --panel: #111a35; --panel2: #16214a; --border: #2a3a6e;
  --text: #e8edff; --muted: #a3b0da; --blue: #3b82f6; --green: #22c55e;
  --amber: #fbbf24; --red: #f87171; --purple: #8b5cf6;
}
* { box-sizing: border-box; }
html, body { margin: 0; background: var(--bg); color: var(--text);
  font-family: "Source Sans Pro", system-ui, -apple-system, Segoe UI, Roboto, sans-serif; }
body { padding: 2px; height: __HEIGHT__px; overflow: hidden; }
.app { display: flex; flex-direction: column; gap: 10px; height: 100%; }

.toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 8px 10px; }
.toolbar .sep { width: 1px; align-self: stretch; background: var(--border); margin: 0 4px; }
button { font: inherit; font-size: 0.9rem; color: var(--text); background: var(--panel2);
  border: 1px solid var(--border); border-radius: 8px; padding: 6px 12px; cursor: pointer; }
button:hover:not(:disabled) { border-color: var(--blue); background: #1b2a5c; }
button:disabled { opacity: 0.4; cursor: default; }
button.primary { background: var(--blue); border-color: var(--blue); color: #fff; font-weight: 700; }
button.primary:hover:not(:disabled) { background: #2f6fe0; }
button:focus-visible, select:focus-visible, input:focus-visible { outline: 2px solid #93c5fd; outline-offset: 2px; }
select { font: inherit; font-size: 0.9rem; color: var(--text); background: var(--panel2);
  border: 1px solid var(--border); border-radius: 8px; padding: 5px 8px; }
label.small { color: var(--muted); font-size: 0.82rem; display: flex; align-items: center; gap: 6px; }
.zoomval { min-width: 44px; text-align: center; color: var(--muted); font-size: 0.85rem; }

.progress { display: flex; align-items: center; gap: 10px; background: var(--panel);
  border: 1px solid var(--border); border-radius: 12px; padding: 8px 12px; }
.progress .count { white-space: nowrap; font-weight: 700; font-size: 0.9rem; }
.progress input[type=range] { flex: 1; accent-color: var(--blue); }

.main { display: flex; flex-wrap: wrap; gap: 10px; flex: 1; min-height: 0; }
.canvas { flex: 3 1 520px; min-height: 260px; overflow: auto; background: var(--panel);
  border: 1px solid var(--border); border-radius: 12px; position: relative; }
.side { flex: 1 1 290px; min-width: 260px; display: flex; flex-direction: column; gap: 10px; overflow: auto; }
.card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; }
.card h4 { margin: 0 0 6px 0; font-size: 0.72rem; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.title { font-size: 1.1rem; font-weight: 800; margin-bottom: 4px; }
.title.accept { color: var(--green); } .title.error { color: var(--red); }
.expl { color: var(--text); font-size: 0.92rem; line-height: 1.45; }
.prod { display: inline-block; margin-top: 8px; padding: 3px 10px; border-radius: 8px; font-family: monospace;
  font-weight: 700; background: rgba(59,130,246,.16); border: 1px solid rgba(59,130,246,.55); color: #bfdbfe; }

.tape { display: flex; flex-wrap: wrap; gap: 6px; }
.tok { font-family: monospace; font-weight: 700; padding: 3px 10px; border-radius: 8px;
  border: 1px solid var(--border); color: var(--muted); }
.tok.done { opacity: .45; text-decoration: line-through; }
.tok.look { color: #111827; background: var(--amber); border-color: var(--amber); }
.stackbox { display: flex; flex-direction: column; gap: 4px; max-height: 190px; overflow: auto; }
.cell { font-family: monospace; font-weight: 700; padding: 3px 12px; border-radius: 6px;
  border: 1px solid var(--border); background: #0e1530; }
.cell.top { border-color: var(--blue); background: rgba(59,130,246,.2); }
.stackhint { color: var(--muted); font-size: .75rem; margin-top: 4px; }

.legend { display: flex; flex-wrap: wrap; gap: 8px 14px; font-size: .8rem; color: var(--muted); }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 14px; height: 14px; border-radius: 4px; border: 2px solid; display: inline-block; }
.sw.pending { background: #1e293b; border-color: #64748b; border-style: dashed; }
.sw.nt { background: #1d4ed8; border-color: #60a5fa; }
.sw.t { background: #15803d; border-color: #4ade80; }
.sw.eps { background: #b45309; border-color: #fbbf24; }
.sw.err { background: #b91c1c; border-color: #fca5a5; }
.sw.trying { background: #1e293b; border-color: #60a5fa; border-style: dashed; }
.sw.cached { background: #1d4ed8; border-color: #c4b5fd; border-style: dotted; }
.sw.rel { background: transparent; border-color: #fbbf24; border-style: dashed; }
.sw.cur { background: transparent; border-color: #facc15; box-shadow: 0 0 6px #facc15; }

svg { display: block; }
.edge { stroke: #5b6b9a; stroke-width: 2; fill: none; transition: opacity .35s; }
.node { transition: opacity .35s; }
.node.hidden, .edge.hidden { opacity: 0; }
.node rect { stroke-width: 2; rx: 10; ry: 10; transition: fill .25s, stroke .25s; }
.node text { font-family: ui-monospace, Menlo, Consolas, monospace; font-weight: 700; font-size: 15px;
  text-anchor: middle; dominant-baseline: central; fill: #f8fafc; }
.node.pending rect { fill: #1e293b; stroke: #64748b; stroke-dasharray: 5 4; }
.node.pending text { fill: #cbd5e1; }
.node.expanded rect { fill: #1d4ed8; stroke: #60a5fa; }
.node.matched rect { fill: #15803d; stroke: #4ade80; }
.node.epsilon rect { fill: #b45309; stroke: #fbbf24; }
.node.error rect { fill: #b91c1c; stroke: #fca5a5; }
.node.current rect { stroke: #facc15; stroke-width: 4; filter: drop-shadow(0 0 7px #facc15); }
.node.trying rect { fill: #1e293b; stroke: #60a5fa; stroke-dasharray: 5 4; }
.node.done rect { fill: #1d4ed8; stroke: #60a5fa; }
.node.failed rect { fill: #b91c1c; stroke: #fca5a5; }
.node.related rect { stroke: #fbbf24; stroke-width: 3; stroke-dasharray: 6 3; }
.node.cached rect { stroke: #c4b5fd; stroke-dasharray: 2 3; }
.node.nt-pending rect { stroke: #60a5fa; }
.node.t-pending rect { stroke: #4ade80; }

.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
@media (prefers-reduced-motion: reduce) { .node, .edge { transition: none; } }
</style>
</head>
<body>
<div class="app">

  <div class="toolbar" role="toolbar" aria-label="Playback controls">
    <button id="prev" title="Previous step">&#9198; Previous</button>
    <button id="play" class="primary" title="Play">&#9654; Play</button>
    <button id="pause" title="Pause">&#9208; Pause</button>
    <button id="stop" title="Stop and go back to the start">&#9209; Stop</button>
    <button id="replay" title="Replay from the beginning">&#8635; Replay</button>
    <button id="next" title="Next step">Next &#9197;</button>
    <span class="sep"></span>
    <label class="small">Speed
      <select id="speed" aria-label="Speed">
        <option value="0.5">0.5x</option>
        <option value="1" selected>1x</option>
        <option value="1.5">1.5x</option>
        <option value="2">2x</option>
        <option value="3">3x</option>
      </select>
    </label>
    <span class="sep"></span>
    <button id="zout" title="Zoom out">&minus;</button>
    <span class="zoomval" id="zoomval">100%</span>
    <button id="zin" title="Zoom in">+</button>
    <button id="zfit" title="Fit the whole tree">Fit</button>
  </div>

  <div class="progress">
    <span class="count" id="count">Step 0 of 0</span>
    <input type="range" id="slider" min="0" max="0" value="0" aria-label="Step">
  </div>

  <div class="main">
    <div class="canvas" id="canvas"><svg id="svg" role="img" aria-label="Parse tree"></svg></div>

    <div class="side">
      <div class="card">
        <h4>What is happening</h4>
        <div class="title" id="etitle"></div>
        <div class="expl" id="etext"></div>
        <div id="eprod"></div>
      </div>
      <div class="card">
        <h4>Input tape (pointer = lookahead)</h4>
        <div class="tape" id="tape"></div>
      </div>
      <div class="card">
        <h4 id="stacktitle">Parser stack</h4>
        <div class="stackbox" id="stack"></div>
        <div class="stackhint" id="stackhint">Top of the stack is first.</div>
      </div>
      <div class="card">
        <h4>Legend</h4>
        <div class="legend">
          <span data-m="s"><i class="sw pending"></i>Waiting</span>
          <span data-m="s"><i class="sw nt"></i>Expanded non-terminal</span>
          <span data-m="d"><i class="sw trying"></i>Being tried</span>
          <span data-m="u"><i class="sw nt"></i>Reduced non-terminal</span>
          <span data-m="u"><i class="sw rel"></i>Part of this reduction</span>
          <span data-m="d"><i class="sw nt"></i>Completed non-terminal</span>
          <span data-m="b"><i class="sw t"></i>Terminal (matched / shifted)</span>
          <span data-m="b"><i class="sw eps"></i>ε (empty)</span>
          <span data-m="s"><i class="sw err"></i>Error</span>
          <span data-m="d"><i class="sw err"></i>Failed / mismatch</span>
          <span data-m="d"><i class="sw cached"></i>Reused (memoized)</span>
          <span data-m="b"><i class="sw cur"></i>Current node</span>
        </div>
      </div>
    </div>
  </div>

  <div class="sr" id="live" aria-live="polite"></div>
</div>

<script>
(function () {
  "use strict";
  var D = /*__DATA__*/null;
  var NS = "http://www.w3.org/2000/svg";
  var N = D.events.length;
  var DYN = !!D.dynamic, BU = !!D.bottom_up;
  var NH = D.node_height || 38, HGAP = 22, VGAP = 84, PAD = 30;
  var step = 0, timer = null, scale = 1, autoFit = true;
  var W = D.width, H = D.height;
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function $(id) { return document.getElementById(id); }
  function el(name, attrs) {
    var e = document.createElementNS(NS, name);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function nodeW(sym) { return Math.max(54, String(sym).length * 10 + 26); }

  var svg = $("svg"), canvas = $("canvas");
  var edgeEls = {}, nodeEls = {};

  $("stacktitle").textContent = D.labels.stack_title;
  $("stackhint").textContent = D.labels.stack_hint;
  Array.prototype.forEach.call(document.querySelectorAll(".legend [data-m]"), function (s) {
    var m = s.getAttribute("data-m");
    if (m !== "b" && m !== (BU ? "u" : (DYN ? "d" : "s"))) s.style.display = "none";
  });

  // ---------- element creation ----------

  function makeEdge(n) {
    var path = el("path", { "class": "edge hidden" });
    svg.insertBefore(path, svg.firstChild);   // edges below nodes
    edgeEls[n.id] = path;
  }

  function makeNode(n) {
    var g = el("g", { "class": "node hidden" });
    n.w = nodeW(n.sym);
    var rect, text;
    if (DYN) {
      rect = el("rect", { x: -n.w / 2, y: -NH / 2, width: n.w, height: NH });
      text = el("text", { x: 0, y: 0 });
    } else {
      rect = el("rect", { x: n.x - n.w / 2, y: n.y - NH / 2, width: n.w, height: NH });
      text = el("text", { x: n.x, y: n.y });
    }
    text.textContent = n.sym;            // textContent: never interpreted as HTML
    g.appendChild(rect); g.appendChild(text);
    svg.appendChild(g);
    nodeEls[n.id] = g;
  }

  function ensure(n) {
    if (nodeEls[n.id]) return;
    if (n.parent !== null && n.parent !== undefined) makeEdge(n);
    makeNode(n);
  }

  if (!DYN) {
    D.nodes.forEach(function (n) {
      if (n.parent !== null) {
        var p = D.nodes[n.parent];
        var y1 = p.y + NH / 2, y2 = n.y - NH / 2, mid = (y1 + y2) / 2;
        var path = el("path", { "class": "edge hidden",
          d: "M" + p.x + "," + y1 + " C" + p.x + "," + mid + " " + n.x + "," + mid + " " + n.x + "," + y2 });
        svg.appendChild(path);
        edgeEls[n.id] = path;
      }
    });
    D.nodes.forEach(makeNode);
  }

  // ---------- zoom / follow ----------

  function applyViewBox() { svg.setAttribute("viewBox", "0 0 " + W + " " + H); }

  function setZoom(z) {
    scale = Math.max(0.3, Math.min(2.5, z));
    svg.setAttribute("width", Math.round(W * scale));
    svg.setAttribute("height", Math.round(H * scale));
    $("zoomval").textContent = Math.round(scale * 100) + "%";
  }

  function fit() {
    var w = canvas.clientWidth - 4, h = canvas.clientHeight - 4;
    var z = Math.min(1, w / W, h / H);
    setZoom(Math.max(DYN ? 0.45 : 0.3, z));
    canvas.scrollLeft = 0; canvas.scrollTop = 0;
  }

  function nodePos(n) {
    return DYN ? { x: n.cx, y: n.cy } : { x: n.x, y: n.y };
  }

  function follow(nodeId) {
    if (nodeId === null || nodeId === undefined) return;
    var n = D.nodes[nodeId];
    if (DYN && n.tx === undefined) return;
    var tp = DYN ? { x: n.tx, y: n.ty } : nodePos(n);
    var cx = tp.x * scale, cy = tp.y * scale;
    var l = canvas.scrollLeft, t = canvas.scrollTop, w = canvas.clientWidth, h = canvas.clientHeight;
    var m = 70, nl = l, nt = t;
    if (cx - m < l) nl = cx - m; else if (cx + m > l + w) nl = cx + m - w;
    if (cy - m < t) nt = cy - m; else if (cy + m > t + h) nt = cy + m - h;
    if (nl !== l || nt !== t) {
      canvas.scrollTo({ left: Math.max(0, nl), top: Math.max(0, nt),
        behavior: (timer && !reduceMotion) ? "smooth" : "auto" });
    }
  }

  // ---------- dynamic layout + tween ----------

  var anim = null;

  // parent of a node at the current step (bottom-up parents change over time)
  function parentAt(n) {
    if (!BU) return n.parent;
    var r = null;
    for (var i = 0; i < n.pars.length; i++) {
      if (n.pars[i][0] <= step) r = n.pars[i][1]; else break;
    }
    return r;
  }

  function drawDynamic() {
    D.nodes.forEach(function (n) {
      if (!n.vis) return;
      nodeEls[n.id].setAttribute("transform", "translate(" + n.cx + "," + n.cy + ")");
      var pid = parentAt(n);
      if (pid !== null && pid !== undefined && edgeEls[n.id]) {
        var p = D.nodes[pid];
        if (!p.vis) return;
        var y1 = p.cy + NH / 2, y2 = n.cy - NH / 2, mid = (y1 + y2) / 2;
        edgeEls[n.id].setAttribute("d",
          "M" + p.cx + "," + y1 + " C" + p.cx + "," + mid + " " + n.cx + "," + mid + " " + n.cx + "," + y2);
      }
    });
  }

  function layoutDynamic() {
    var kids = {}, vis = [];
    D.nodes.forEach(function (n) {
      n.vis = n.born <= step && (n.removed === null || step < n.removed);
      if (n.vis) {
        ensure(n);
        vis.push(n);
        var pid = parentAt(n);
        n.curParent = pid;
        var key = (pid === null || pid === undefined ? "root" : pid);
        (kids[key] = kids[key] || []).push(n.id);
      }
    });
    if (BU) {
      // children keep the right-hand-side order; roots keep stack order
      Object.keys(kids).forEach(function (key) {
        if (key === "root") {
          var order = D.events[step].forest || [];
          kids[key].sort(function (a, b) { return order.indexOf(a) - order.indexOf(b); });
        } else {
          var ch = D.nodes[parseInt(key, 10)].children;
          kids[key].sort(function (a, b) { return ch.indexOf(a) - ch.indexOf(b); });
        }
      });
    }

    var widths = {};
    function sw(id) {
      var n = D.nodes[id], own = n.w, list = kids[id] || [];
      if (!list.length) { widths[id] = own; return own; }
      var total = 0;
      list.forEach(function (c) { total += sw(c); });
      total += HGAP * (list.length - 1);
      widths[id] = Math.max(own, total);
      return widths[id];
    }
    var maxDepth = 0, totalW = 0;
    function place(id, left, depth) {
      var n = D.nodes[id], w = widths[id];
      n.tx = left + w / 2;
      n.ty = PAD + NH / 2 + depth * VGAP;
      if (depth > maxDepth) maxDepth = depth;
      var list = kids[id] || [];
      if (list.length) {
        var used = 0;
        list.forEach(function (c) { used += widths[c]; });
        used += HGAP * (list.length - 1);
        var cl = left + (w - used) / 2;
        list.forEach(function (c) { place(c, cl, depth + 1); cl += widths[c] + HGAP; });
      }
    }
    var roots = kids["root"] || [];
    var left = PAD;
    roots.forEach(function (r) { totalW += sw(r); });
    roots.forEach(function (r) { place(r, left, 0); left += widths[r] + HGAP; });

    W = Math.max(400, totalW + 2 * PAD);
    H = Math.max(160, PAD * 2 + NH + maxDepth * VGAP);
    applyViewBox();
    if (autoFit) fit(); else setZoom(scale);

    // start tween: newly visible nodes appear where they belong
    vis.forEach(function (n) {
      if (!n.shown) { n.cx = n.tx; n.cy = n.ty; n.shown = true; }
      n.fx = n.cx; n.fy = n.cy;
    });
    D.nodes.forEach(function (n) { if (!n.vis) n.shown = false; });

    if (anim) cancelAnimationFrame(anim);
    if (reduceMotion) {
      vis.forEach(function (n) { n.cx = n.tx; n.cy = n.ty; });
      drawDynamic();
      return;
    }
    var t0 = null, dur = 320;
    function frame(ts) {
      if (t0 === null) t0 = ts;
      var k = Math.min(1, (ts - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      vis.forEach(function (n) {
        n.cx = n.fx + (n.tx - n.fx) * e;
        n.cy = n.fy + (n.ty - n.fy) * e;
      });
      drawDynamic();
      anim = k < 1 ? requestAnimationFrame(frame) : null;
    }
    anim = requestAnimationFrame(frame);
  }

  // ---------- state helpers ----------

  function stateAt(n) {
    var st = n.states[0][1];
    for (var i = 0; i < n.states.length; i++) {
      if (n.states[i][0] <= step) st = n.states[i][1]; else break;
    }
    return st;
  }

  function render() {
    var ev = D.events[step];

    if (DYN) {
      layoutDynamic();
      D.nodes.forEach(function (n) {
        var g = nodeEls[n.id];
        if (!g) return;
        if (!n.vis) {
          g.setAttribute("class", "node hidden");
          if (edgeEls[n.id]) edgeEls[n.id].setAttribute("class", "edge hidden");
          return;
        }
        var cls = "node " + stateAt(n) + (n.cached ? " cached" : "");
        if (ev.node === n.id) cls += " current";
        else if (ev.related && ev.related.indexOf(n.id) >= 0) cls += " related";
        g.setAttribute("class", cls);
        if (edgeEls[n.id]) {
          var hasParent = n.curParent !== null && n.curParent !== undefined;
          edgeEls[n.id].setAttribute("class", "edge" + (hasParent ? "" : " hidden"));
        }
      });
    } else {
      D.nodes.forEach(function (n) {
        var g = nodeEls[n.id];
        var cls = "node";
        if (n.born > step) {
          cls += " hidden";
        } else {
          var finished = n.done !== null && n.done <= step;
          cls += " " + (finished ? n.final : "pending");
          if (!finished) cls += (n.kind === "nt" ? " nt-pending" : (n.kind === "t" ? " t-pending" : ""));
          if (ev.node === n.id && ev.kind !== "accept") cls += " current";
        }
        g.setAttribute("class", cls);
        if (n.parent !== null) {
          edgeEls[n.id].setAttribute("class", "edge" + (n.born > step ? " hidden" : ""));
        }
      });
    }

    $("count").textContent = "Step " + step + " of " + (N - 1);
    $("slider").value = step;

    var title = $("etitle");
    title.textContent = ev.title;
    var bad = ev.kind === "error" || ev.kind === "reject";
    title.className = "title" + (ev.kind === "accept" ? " accept" : (bad ? " error" : ""));
    $("etext").textContent = ev.text;
    var prod = $("eprod"); clear(prod);
    if (ev.production) {
      var s = document.createElement("span");
      s.className = "prod"; s.textContent = ev.production;
      prod.appendChild(s);
    }

    var tape = $("tape"); clear(tape);
    D.tokens.forEach(function (tok, i) {
      var s = document.createElement("span");
      s.className = "tok" + (i < ev.pos ? " done" : (i === ev.pos ? " look" : ""));
      s.textContent = tok;
      tape.appendChild(s);
    });

    var stack = $("stack"); clear(stack);
    for (var i = ev.stack.length - 1; i >= 0; i--) {
      var c = document.createElement("div");
      c.className = "cell" + (i === ev.stack.length - 1 ? " top" : "");
      c.textContent = ev.stack[i];
      stack.appendChild(c);
    }

    $("prev").disabled = step === 0;
    $("next").disabled = step >= N - 1;
    $("pause").disabled = !timer;
    $("play").disabled = !!timer;
    $("stop").disabled = (step === 0 && !timer);

    $("live").textContent = ev.title + ". " + ev.text;
    follow(ev.node);
  }

  function delay() { return 1400 / parseFloat($("speed").value); }

  function tick() {
    if (step >= N - 1) { pause(); return; }
    step += 1; render();
    if (step >= N - 1) { pause(); return; }
    timer = setTimeout(tick, delay());
  }

  function play() {
    if (timer) return;
    if (step >= N - 1) step = 0;
    timer = setTimeout(tick, delay());
    render();
  }
  function pause() {
    if (timer) { clearTimeout(timer); timer = null; }
    render();
  }
  function goto(k) {
    if (timer) { clearTimeout(timer); timer = null; }
    step = Math.max(0, Math.min(N - 1, k)); render();
  }

  $("play").onclick = play;
  $("pause").onclick = pause;
  $("stop").onclick = function () { goto(0); canvas.scrollTo(0, 0); };
  $("replay").onclick = function () { goto(0); play(); };
  $("prev").onclick = function () { goto(step - 1); };
  $("next").onclick = function () { goto(step + 1); };
  $("slider").max = N - 1;
  $("slider").oninput = function () { goto(parseInt(this.value, 10)); };
  $("zin").onclick = function () { autoFit = false; setZoom(scale * 1.2); follow(D.events[step].node); };
  $("zout").onclick = function () { autoFit = false; setZoom(scale / 1.2); follow(D.events[step].node); };
  $("zfit").onclick = function () { autoFit = true; fit(); };
  $("speed").onchange = function () {
    if (timer) { clearTimeout(timer); timer = setTimeout(tick, delay()); }
  };
  window.addEventListener("resize", function () { if (autoFit) fit(); });

  // test hook (read-only state for automated checks)
  window.__player = {
    state: function () { return { step: step, playing: !!timer, scale: scale, total: N }; },
    visible: function () {
      return D.nodes.filter(function (n) {
        return n.born <= step && (n.removed === undefined || n.removed === null || step < n.removed);
      }).length;
    }
  };

  applyViewBox();
  setZoom(1);
  if (!DYN) fit();
  render();
})();
</script>
</body>
</html>
"""
