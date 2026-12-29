/* charts: small hand-written SVG charts. No libraries, works offline.
   Rules followed: thin marks, hairline grid, 2px gaps, legend for 2+ series, hover tips on every mark,
   text in ink tokens (never the series colour), a table view behind every figure. */
"use strict";

const C = {
  dev: "var(--dev)", val: "var(--val)", s1: "var(--s1)", s2: "var(--s2)", s3: "var(--s3)", s4: "var(--s4)",
  good: "var(--good)", bad: "var(--bad)", warn: "var(--warn)", llm: "var(--llm)", code: "var(--code)", muted: "var(--locked)", ink: "var(--ink2)",
};
const ROLE = {
  hypothesis: { label: "Hypothesis agent", color: C.s1 },
  critic_thesis: { label: "Thesis critic", color: C.s2 },
  implement: { label: "Implementer", color: C.s3 },
  critic_results: { label: "Results critic", color: C.s4 },
  single: { label: "Single agent", color: C.llm },
};
const OUTCOME_COLOR = { good: C.good, bad: C.bad, warn: C.warn, neutral: C.muted };

function niceTicks(lo, hi, n) {
  n = n || 5;
  if (lo === hi) { lo -= 1; hi += 1; }
  const span = hi - lo, raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) || raw;
  const a = Math.floor(lo / step) * step, b = Math.ceil(hi / step) * step, t = [];
  for (let v = a; v <= b + step * 1e-6; v += step) t.push(Math.abs(v) < step * 1e-9 ? 0 : +v.toFixed(10));
  return t;
}
const tickFmt = t => (Math.abs(t) >= 1000 ? fmt.k(t) : (Math.abs(t) < 0.01 && t !== 0 ? t.toExponential(0) : String(+t.toPrecision(3))));

/* figure wrapper: title, subtitle, body, optional legend, optional table view */
function figure(o) {
  const id = "f" + Math.random().toString(36).slice(2, 8);
  const table = o.table ? `<div class="scroll-x" id="${id}-t" hidden><table class="tbl"><thead><tr>${o.table.head.map((h, i) => `<th class="${i ? "r" : ""}">${esc(h)}</th>`).join("")}</tr></thead><tbody>${o.table.rows.map(r => `<tr>${r.map((c, i) => `<td class="${i ? "r" : ""}">${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>` : "";
  const legend = o.legend && o.legend.length > 1 || o.forceLegend ? `<div class="legend">${o.legend.map(l => `<span><i class="${l.line ? "ln" : ""}" style="background:${l.color}"></i>${esc(l.label)}</span>`).join("")}</div>` : "";
  return `<figure class="fig" ${o.note ? "" : ""}>
    <div class="fig-head"><div><div class="fig-title">${esc(o.title || "")}</div>${o.sub ? `<div class="fig-sub">${o.sub}</div>` : ""}</div>
    ${o.table ? `<button class="tbl-toggle" data-fig="${id}" aria-expanded="false">View as table</button>` : ""}${o.noteBtn || ""}</div>
    <div id="${id}-c">${o.svg}</div>${table}${legend}</figure>`;
}
document.addEventListener("click", e => {
  const b = e.target.closest && e.target.closest(".tbl-toggle");
  if (!b) return;
  const id = b.dataset.fig, t = document.getElementById(id + "-t"), c = document.getElementById(id + "-c");
  const show = t.hidden;
  t.hidden = !show; c.hidden = show; b.textContent = show ? "View as chart" : "View as table"; b.setAttribute("aria-expanded", String(show));
});

/* ---------- funnel: stages narrowing to the locked holdout */
function funnelChart(stages, opts) {
  opts = opts || {};
  const W = 640, rowH = 62, left = 200, right = 56, H = stages.length * rowH + (opts.lock ? 70 : 6);
  const max = Math.max(1, stages[0].n);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.aria || "Funnel of ideas through the pipeline")}"><g class="ax">`;
  stages.forEach((st, i) => {
    const y = i * rowH + 8, w = Math.max(st.n > 0 ? 3 : 0, (W - left - right) * st.n / max);
    const prev = i ? stages[i - 1].n : null;
    const lost = prev != null ? prev - st.n : 0;
    s += `<text class="lbl" x="${left - 14}" y="${y + 21}" text-anchor="end" style="font-size:13px">${esc(st.label)}</text>`;
    s += `<rect x="${left}" y="${y}" width="${W - left - right}" height="34" fill="var(--wash)" rx="2"/>`;
    s += `<rect class="mark" x="${left}" y="${y}" width="${w}" height="34" fill="${i === stages.length - 1 && st.n ? C.good : C.s1}" rx="2" data-tip="${esc(st.label)}: ${st.n}${prev != null ? "\n" + lost + " dropped here" : ""}"/>`;
    s += `<text class="lbl strong num" x="${left + w + 8}" y="${y + 22}" style="font-size:14px">${st.n}</text>`;
    if (lost > 0) s += `<text class="lbl sm num" x="${W - right + 8}" y="${y + 22}">−${lost}</text>`;
  });
  if (opts.lock) {
    const y = stages.length * rowH + 8;
    s += `<text class="lbl" x="${left - 14}" y="${y + 21}" text-anchor="end" style="font-size:13px">Holdout 2022+</text>`;
    s += `<rect x="${left}" y="${y}" width="${W - left - right}" height="34" fill="none" stroke="var(--axis)" stroke-dasharray="4 3" rx="2"/>`;
    s += `<text class="lbl" x="${left + 12}" y="${y + 22}">🔒  sealed. Never opened. One shot, for a validated candidate only.</text>`;
  }
  return s + "</g></svg>";
}

/* ---------- horizontal stacked bar (tokens by role, outcome mix) */
function stackBar(segs, o) {
  o = o || {};
  const W = o.w || 520, H = o.h || 22, total = segs.reduce((a, b) => a + b.value, 0) || 1;
  let x = 0, s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Stacked bar")}">`;
  segs.forEach(g => {
    if (!g.value) return;
    const w = (W * g.value) / total, gap = 2;
    s += `<rect class="mark" x="${x}" y="0" width="${Math.max(1, w - gap)}" height="${H}" fill="${g.color}" rx="2" data-tip="${esc(g.label)}: ${esc(g.show != null ? g.show : g.value)}"/>`;
    if (o.inline && w > 60) s += `<text x="${x + 8}" y="${H / 2 + 4}" font-size="11" fill="#fff" font-family="var(--sans)">${esc(g.short || g.label)}</text>`;
    x += w;
  });
  return s + "</svg>";
}

/* ---------- grouped columns (IC by year, quintile returns) */
function columns(o) {
  const W = o.w || 480, H = o.h || 230, m = { l: 46, r: 12, t: 14, b: 36 };
  const cats = o.cats, series = o.series;
  const all = series.flatMap(s => s.values).filter(v => v != null && isFinite(v));
  if (!all.length) return `<div class="empty">No data</div>`;
  let lo = Math.min(0, ...all), hi = Math.max(0, ...all);
  if (lo === hi) hi = lo + 1;
  const ticks = niceTicks(lo, hi, 4); lo = ticks[0]; hi = ticks[ticks.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b, y = v => m.t + ih - ((v - lo) / (hi - lo)) * ih;
  const band = iw / cats.length, gap = 2, nS = series.length;
  const bw = Math.min(24, (band * 0.72 - gap * (nS - 1)) / nS);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Column chart")}"><g class="ax">`;
  ticks.forEach(t => { s += `<line class="grid" x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${esc(o.yFmt ? o.yFmt(t) : tickFmt(t))}</text>`; });
  s += `<line class="base" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
  cats.forEach((c, i) => {
    const cx = m.l + band * i + band / 2, groupW = bw * nS + gap * (nS - 1);
    series.forEach((se, k) => {
      const v = se.values[i]; if (v == null || !isFinite(v)) return;
      const x = cx - groupW / 2 + k * (bw + gap), y0 = y(0), y1 = y(v), top = Math.min(y0, y1), h = Math.max(1.5, Math.abs(y0 - y1));
      const r = Math.min(4, h / 2);
      // 4px rounded data-end, square at the baseline
      const up = v >= 0;
      const path = up
        ? `M${x},${top + h} V${top + r} Q${x},${top} ${x + r},${top} H${x + bw - r} Q${x + bw},${top} ${x + bw},${top + r} V${top + h} Z`
        : `M${x},${top} V${top + h - r} Q${x},${top + h} ${x + r},${top + h} H${x + bw - r} Q${x + bw},${top + h} ${x + bw},${top + h - r} V${top} Z`;
      s += `<path class="mark" d="${path}" fill="${se.color}" data-tip="${esc((se.name ? se.name + "\n" : "") + c + ": " + (o.vFmt ? o.vFmt(v) : fmt.n(v, 4)))}"/>`;
    });
    s += `<text x="${cx}" y="${H - 14}" text-anchor="middle">${esc(c)}</text>`;
  });
  if (o.xTitle) s += `<text x="${m.l + iw / 2}" y="${H - 1}" text-anchor="middle">${esc(o.xTitle)}</text>`;
  return s + "</g></svg>";
}

/* ---------- lines with markers (net Sharpe vs cost) */
function lineChart(o) {
  const W = o.w || 480, H = o.h || 230, m = { l: 46, r: 16, t: 14, b: 38 };
  const xs = o.xs, all = o.series.flatMap(s => s.values).filter(v => v != null && isFinite(v));
  if (!all.length) return `<div class="empty">No data</div>`;
  let lo = Math.min(0, ...all), hi = Math.max(0, ...all);
  const ticks = niceTicks(lo, hi, 4); lo = ticks[0]; hi = ticks[ticks.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const y = v => m.t + ih - ((v - lo) / (hi - lo)) * ih;
  const xmin = Math.min(...xs), xmax = Math.max(...xs), x = v => m.l + ((v - xmin) / (xmax - xmin || 1)) * iw;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Line chart")}"><g class="ax">`;
  ticks.forEach(t => { s += `<line class="grid" x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${esc(tickFmt(t))}</text>`; });
  s += `<line class="base" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
  xs.forEach(v => { s += `<text x="${x(v)}" y="${H - 18}" text-anchor="middle">${esc(v)}</text>`; });
  s += `<text x="${m.l + iw / 2}" y="${H - 3}" text-anchor="middle">${esc(o.xTitle || "")}</text>`;
  o.series.forEach(se => {
    const pts = se.values.map((v, i) => v == null ? null : [x(xs[i]), y(v), v, xs[i]]).filter(Boolean);
    if (pts.length > 1) s += `<polyline fill="none" stroke="${se.color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" points="${pts.map(p => p[0] + "," + p[1]).join(" ")}"/>`;
    pts.forEach(p => { s += `<circle class="mark" cx="${p[0]}" cy="${p[1]}" r="4.5" fill="${se.color}" stroke="var(--panel)" stroke-width="2" data-tip="${esc(se.name)}\n${esc(p[3])} bps: ${fmt.n(p[2], 2)}"/>`; });
  });
  return s + "</g></svg>";
}

/* ---------- intervals: point + 95% range per row */
function intervals(o) {
  const rows = o.rows.filter(r => r.point != null), W = o.w || 560, rh = 40, m = { l: 150, r: 20, t: 8, b: 30 }, H = rows.length * rh + m.t + m.b;
  if (!rows.length) return `<div class="empty">No data</div>`;
  let lo = Math.min(0, ...rows.map(r => r.lo != null ? r.lo : r.point)), hi = Math.max(0, ...rows.map(r => r.hi != null ? r.hi : r.point));
  const ticks = niceTicks(lo, hi, 5); lo = ticks[0]; hi = ticks[ticks.length - 1];
  const x = v => m.l + ((v - lo) / (hi - lo)) * (W - m.l - m.r);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Intervals")}"><g class="ax">`;
  ticks.forEach(t => { s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${m.t}" y2="${H - m.b}"/><text x="${x(t)}" y="${H - 12}" text-anchor="middle">${esc(tickFmt(t))}</text>`; });
  s += `<line class="base" x1="${x(0)}" x2="${x(0)}" y1="${m.t}" y2="${H - m.b}" style="stroke:var(--ink2)"/>`;
  rows.forEach((r, i) => {
    const cy = m.t + i * rh + rh / 2;
    s += `<text class="lbl" x="${m.l - 12}" y="${cy + 4}" text-anchor="end">${esc(r.label)}</text>`;
    if (r.lo != null && r.hi != null) s += `<line x1="${x(r.lo)}" x2="${x(r.hi)}" y1="${cy}" y2="${cy}" stroke="${r.color}" stroke-width="2" stroke-linecap="round" opacity="0.55"/>`;
    s += `<circle class="mark" cx="${x(r.point)}" cy="${cy}" r="5" fill="${r.color}" stroke="var(--panel)" stroke-width="2" data-tip="${esc(r.label)}\n${esc(o.pointName || "Value")}: ${fmt.n(r.point, 2)}${r.lo != null ? "\n95% range: " + fmt.n(r.lo, 2) + " to " + fmt.n(r.hi, 2) : ""}"/>`;
  });
  return s + "</g></svg>";
}

/* ---------- gauge: where a statistic sits against its gate */
function gauge(o) {
  const W = o.w || 480, H = 62, m = { l: 8, r: 8 };
  let lo = o.min, hi = o.max; const x = v => m.l + ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (W - m.l - m.r);
  const gx = x(o.gate), vx = x(o.value), pass = o.value >= o.gate;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Gauge")}"><g class="ax">`;
  s += `<rect x="${m.l}" y="20" width="${gx - m.l}" height="10" fill="var(--bad-bg)" rx="2"/><rect x="${gx}" y="20" width="${W - m.r - gx}" height="10" fill="var(--good-bg)" rx="2"/>`;
  s += `<line x1="${gx}" x2="${gx}" y1="12" y2="38" stroke="var(--ink)" stroke-width="2"/><text x="${gx}" y="9" text-anchor="middle" class="lbl strong" style="fill:var(--ink)">gate ${esc(fmt.n(o.gate, 1))}</text>`;
  s += `<circle class="mark" cx="${vx}" cy="25" r="7" fill="${o.color || (pass ? C.good : C.bad)}" stroke="var(--panel)" stroke-width="2" data-tip="${esc(o.label || "Value")}: ${fmt.n(o.value, 3)}\nGate: ${fmt.n(o.gate, 2)}\nMargin: ${fmt.sg(o.value - o.gate, 3)}"/>`;
  s += `<text x="${vx}" y="54" text-anchor="middle" class="lbl strong" style="fill:var(--ink)">${esc(o.label ? o.label + " " : "")}${esc(fmt.n(o.value, 2))}</text>`;
  s += `<text x="${m.l}" y="54">${esc(lo)}</text><text x="${W - m.r}" y="54" text-anchor="end">${esc(hi)}</text>`;
  return s + "</g></svg>";
}

/* ---------- histogram of t-stats with a gate line */
function histogram(o) {
  const W = o.w || 600, H = o.h || 250, m = { l: 46, r: 14, t: 16, b: 40 };
  const lo = o.lo, hi = o.hi, nb = o.bins || 32, bw = (hi - lo) / nb;
  const counts = o.series.map(se => { const c = new Array(nb).fill(0); se.values.forEach(v => { if (v == null) return; const i = Math.min(nb - 1, Math.max(0, Math.floor((v - lo) / bw))); c[i]++; }); return c; });
  const maxC = Math.max(1, ...counts.flat());
  const ticks = niceTicks(0, maxC, 4), top = ticks[ticks.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b, x = v => m.l + ((v - lo) / (hi - lo)) * iw, y = v => m.t + ih - (v / top) * ih;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Histogram")}"><g class="ax">`;
  ticks.forEach(t => { s += `<line class="grid" x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/><text x="${m.l - 8}" y="${y(t) + 4}" text-anchor="end">${t}</text>`; });
  s += `<line class="base" x1="${m.l}" x2="${W - m.r}" y1="${y(0)}" y2="${y(0)}"/>`;
  for (let v = Math.ceil(lo); v <= hi; v += 1) s += `<text x="${x(v)}" y="${H - 20}" text-anchor="middle">${v}</text>`;
  s += `<text x="${m.l + iw / 2}" y="${H - 4}" text-anchor="middle">${esc(o.xTitle || "")}</text>`;
  const nS = o.series.length;
  counts.forEach((c, k) => c.forEach((n, i) => {
    if (!n) return;
    const sub = (x(lo + bw) - x(lo)) / nS, bx = x(lo + i * bw) + k * sub + 1, w = Math.max(1, sub - 2), h = y(0) - y(n);
    s += `<rect class="mark" x="${bx}" y="${y(n)}" width="${w}" height="${h}" fill="${o.series[k].color}" rx="2" data-tip="${esc(o.series[k].name)}\nt from ${fmt.n(lo + i * bw, 1)} to ${fmt.n(lo + (i + 1) * bw, 1)}: ${n} signals"/>`;
  }));
  if (o.gate != null) { const gx = x(o.gate); s += `<line x1="${gx}" x2="${gx}" y1="${m.t - 4}" y2="${y(0)}" stroke="var(--ink)" stroke-width="2"/><text x="${gx + 6}" y="${m.t + 6}" class="lbl strong" style="fill:var(--ink)">gate t = ${esc(o.gate)}</text>`; }
  return s + "</g></svg>";
}

/* ---------- strip plot: one dot per idea on a t-stat axis */
function strip(o) {
  const W = o.w || 600, rh = 34, m = { l: 150, r: 20, t: 10, b: 30 }, rows = o.rows, H = rows.length * rh + m.t + m.b;
  const lo = o.lo, hi = o.hi, x = v => m.l + ((v - lo) / (hi - lo)) * (W - m.l - m.r);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Strip plot")}"><g class="ax">`;
  for (let v = Math.ceil(lo); v <= hi; v += 1) s += `<line class="grid" x1="${x(v)}" x2="${x(v)}" y1="${m.t}" y2="${H - m.b}"/><text x="${x(v)}" y="${H - 12}" text-anchor="middle">${v}</text>`;
  s += `<line x1="${x(0)}" x2="${x(0)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--axis)"/>`;
  if (o.gate != null) s += `<line x1="${x(o.gate)}" x2="${x(o.gate)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--ink)" stroke-width="2"/><text x="${x(o.gate) - 6}" y="${m.t + 8}" text-anchor="end" class="lbl strong" style="fill:var(--ink)">gate ${esc(o.gate)}</text>`;
  rows.forEach((r, i) => {
    const cy = m.t + i * rh + rh / 2;
    s += `<text class="lbl" x="${m.l - 12}" y="${cy + 4}" text-anchor="end">${esc(r.label)}</text>`;
    r.dots.forEach(d => { if (d.v != null) s += `<circle class="mark" cx="${x(d.v)}" cy="${cy}" r="5" fill="${d.color || C.s1}" stroke="var(--panel)" stroke-width="2" data-tip="${esc(d.tip)}"/>`; });
  });
  return s + "</g></svg>";
}

/* ---------- horizontal bars (one measure across runs) */
function hbars(o) {
  const W = o.w || 520, rh = 34, m = { l: 150, r: 70, t: 4, b: 4 }, rows = o.rows, H = rows.length * rh + m.t + m.b;
  const max = Math.max(1e-9, ...rows.map(r => r.value || 0)) * 1.0;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria || "Bar chart")}"><g class="ax">`;
  rows.forEach((r, i) => {
    const cy = m.t + i * rh + rh / 2, w = r.value == null ? 0 : ((W - m.l - m.r) * r.value) / max;
    s += `<text class="lbl" x="${m.l - 12}" y="${cy + 4}" text-anchor="end">${esc(r.label)}</text>`;
    s += `<rect x="${m.l}" y="${cy - 9}" width="${W - m.l - m.r}" height="18" fill="var(--wash)" rx="2"/>`;
    if (r.value != null) s += `<rect class="mark" x="${m.l}" y="${cy - 9}" width="${Math.max(2, w)}" height="18" fill="${r.color || C.s1}" rx="2" data-tip="${esc(r.label)}\n${esc(r.show != null ? r.show : r.value)}"/>`;
    s += `<text class="lbl strong num" x="${m.l + Math.max(2, w) + 8}" y="${cy + 4}">${esc(r.show != null ? r.show : r.value)}</text>`;
  });
  return s + "</g></svg>";
}

const legendOf = items => items.map(i => ({ label: i.label, color: i.color }));
