/* pages: every screen of the viewer. Each page returns {html, after?, note?} */
"use strict";

const Pages = {};
const href = {
  cand: (run, id) => `#/cand/${encodeURIComponent(run)}/${encodeURIComponent(id)}`,
  run: id => `#/run/${encodeURIComponent(id)}`,
};
const section = (o) => `<section class="panel" ${o.id ? `id="${o.id}"` : ""}>
  <div class="panel-head"><div><h2>${o.title}</h2>${o.sub ? `<p class="sub">${o.sub}</p>` : ""}</div><div class="chips">${o.chips || ""}${o.note ? Notes.btn(o.note) : ""}</div></div>${o.body}</section>`;
const noteT = (type, key, label, h) => ({ type, key, label, href: h });
const runName = (o, id) => ((o.runs || []).find(r => r.id === id) || {}).label || id;
const OUTCOMES = [
  { key: "val_pass", label: "Passed validation", color: C.good },
  { key: "val_fail", label: "Failed validation", color: C.bad },
  { key: "dev_fail", label: "Failed development gates", color: "var(--serious)" },
  { key: "thesis", label: "Stopped by thesis critic", color: C.warn },
  { key: "code", label: "Code never became valid", color: C.muted },
  { key: "revise", label: "Sent back for revision", color: "var(--axis)" },
];
function outcomeKey(c) {
  if (c.val_passed) return "val_pass";
  if (c.status === "rejected_validation") return "val_fail";
  if (c.status === "rejected_thesis") return "thesis";
  if (c.status === "invalid_code") return "code";
  if (c.status === "rejected_dev") return "dev_fail";
  return "revise";
}
function outcomeBar(cands, w) {
  const cnt = {}; cands.forEach(c => { const k = outcomeKey(c); cnt[k] = (cnt[k] || 0) + 1; });
  return stackBar(OUTCOMES.map(o => ({ value: cnt[o.key] || 0, label: o.label, color: o.color, show: (cnt[o.key] || 0) + " of " + cands.length })), { w: w || 260, h: 16, aria: "Outcome mix" });
}
const outcomeLegend = () => `<div class="legend">${OUTCOMES.map(o => `<span><i style="background:${o.color}"></i>${esc(o.label)}</span>`).join("")}</div>`;
const outcomeChip = c => chip(c.status_label, c.tone === "neutral" ? "" : c.tone);
let GATE = { dev: 2.33, val: 1.64 };
const tstat = (v, gate) => v == null ? "–" : `<span class="num" style="${gate != null && v >= gate ? "color:var(--good-ink);font-weight:600" : ""}">${fmt.n(v, 2)}</span>`;

/* ================================================================== STORY */
const PROTO_NAME = { "0.1": "1-day (v0.1)", "0.2": "5-day (v0.2)", "0.3": "5-day + public data (v0.3)", "0.4": "5-day, smoothed + P&L gate (v0.4)" };
const protoChip = p => p ? plainChip(PROTO_NAME[p] || ("v" + p)) : "";
const STATUS_CHIP = { live: () => chip("In live code", "good"), optional: () => chip("In live code, as an optional protocol", "good"), hold: () => chip("On hold, dev copy only", "warn") };
const STAGE_CODE = { start: "0", s1: "1", s1b: "1b", s2: "2", s3: "3", s4: "4", s5a: "5a", s5b: "5b", c2: "C2" };

Pages.story = async (anchor) => {
  const [o, tr, fl] = await Promise.all([api("overview"), api("trust"), api("failures")]);
  const real = o.funnels.real_all, nul = o.funnels.placebo || { runs: [], funnel: real.funnel.map(s => ({ ...s, n: 0 })) };
  const BP = o.by_protocol || {}, J = o.journey || [];
  const gate = o.config.gates.dev.min_ic_tstat_nw, cap = o.config.gates.dev.max_complexity_nodes;
  const fr = real.funnel, ideas = fr[0].n, tested = fr[3].n, dpass = fr[4].n, vpass = fr[5].n;
  const vf = (o.validation_failures || [])[0];
  const allDots = [].concat(...Object.values(BP).map(p => p.dots || []));
  const closest = allDots.filter(d => !d.dev_passed && d.t != null && (d.net_sharpe || 0) > 0).sort((a, b) => b.t - a.t)[0];
  const p1 = BP["0.1"], five = [BP["0.2"], BP["0.3"], BP["0.4"]].filter(Boolean);
  const fiveBt = five.reduce((a, p) => a + p.backtested, 0), fiveNet = five.reduce((a, p) => a + p.net_pos, 0), fiveTo = five.map(p => p.median_turnover).filter(x => x != null);
  const cals = tr.calibrations || {}, ck = Object.keys(cals);
  const cnt = (c, f) => (c.noise ? c.noise[f] || 0 : 0) + (c.expr ? c.expr[f] || 0 : 0);
  const calPassAll = ck.reduce((a, k) => a + cnt(cals[k], "n_pass"), 0), calValAll = ck.reduce((a, k) => a + cnt(cals[k], "n_val_pass"), 0);
  const nullIdeas = (tr.null_runs || []).reduce((a, r) => a + r.candidates.length, 0), nullPass = (tr.null_runs || []).reduce((a, r) => a + r.candidates.filter(c => c.dev_passed).length, 0);
  const rs = fl.repeat_split || {}, ct = fl.complexity_tried || {}, rej = fl.thesis_rejections || [], dup = rej.filter(r => r.kind === "near-duplicate");
  const fix = (o.thesis_fixes || [])[0];

  const result = `Across <b>${real.runs.length}</b> real runs and three versions of the test protocol, the language model proposed <b>${ideas}</b> signal ideas. <b>${tested}</b> reached a backtest, <b>${dpass}</b> cleared the development gates, and <b>${vpass}</b> survived validation.` +
    (closest ? ` The closest idea that also made money after costs, <a href="${href.cand(closest.run, closest.id)}">“${esc(closest.name)}”</a>, reached t = ${fmt.n(closest.t, 2)} against a gate of ${fmt.n(gate, 1)}, with net Sharpe ${fmt.sg(closest.net_sharpe, 2)}.` : "") +
    (o.holdout_touched_any ? ` <b>Warning: at least one run touched the holdout.</b>` : ` The 2022-onward holdout has never been opened.`);

  const findings = [];
  if (rs.memory && rs.no_memory) findings.push({ tone: "good", t: "Memory across runs stopped the repeats", p: `Without memory, ${rs.no_memory.repeats} of ${rs.no_memory.backtested} backtested ideas were an exact repeat of a signal from an earlier run. With memory, ${rs.memory.repeats} of ${rs.memory.backtested}. Matching by name and mechanism, the generator report counted 20% repeats before memory and none in 16 ideas after.`, to: "#/failures/repeats" });
  if (p1 && five.length) findings.push({ tone: "good", t: "Trading costs were the wall at one day, and the 5-day book got past it", p: `At 1 day, ${p1.gross_pos} of ${p1.backtested} backtested ideas earned money before costs and ${p1.net_pos} after. Under the 5-day protocols the median turnover fell from ${fmt.n(p1.median_turnover, 2)} to ${fiveTo.map(x => fmt.n(x, 2)).join(" and ")} of the book a day, and ${fiveNet} of ${fiveBt} made money after costs.`, to: "#/runs" });
  if (closest) findings.push({ tone: "warn", t: "The closest idea so far is still short of the gate", p: `${closest.name} (${closest.run_label}): t = ${fmt.n(closest.t, 2)} against ${fmt.n(gate, 1)}, net Sharpe ${fmt.sg(closest.net_sharpe, 2)}. It did not pass development, so it never saw validation data, and the gate was not moved to let it through.`, to: href.cand(closest.run, closest.id) });
  if (vf) findings.push({ tone: "bad", t: "A signal that looked real in development and was not", p: `${vf.name} cleared the t-statistic gate by ${fmt.n(vf.dev.t - gate, 3)} after several trials, then fell to t = ${fmt.n(vf.val.t, 2)} on validation. The gates do not know how many looks came before.`, to: "#/failures/knife" });
  if (ck.length) findings.push({ tone: "good", t: "Noise does not get through, under any of the three protocols", p: `Before real ideas were scored, 600 random signals were run under each protocol. Passed development: ${ck.map(k => `${cnt(cals[k], "n_pass")} under ${cals[k].label}`).join(", ")}.${calPassAll ? (calValAll ? ` ${calValAll} of those ${calPassAll} then passed validation.` : ` None of those ${calPassAll} passed validation.`) : ""} In a world with shuffled returns, ${nullPass} of ${nullIdeas} language-model ideas passed.`, to: "#/trust" });
  if (ct.hint && ct.no_hint && ct.hint.tried) findings.push({ tone: "good", t: "Telling the implementer the real code-size limit helped", p: `Before the hint, ${ct.no_hint.failed} of ${ct.no_hint.tried} coded ideas never got under the ${cap}-node cap. With it, ${ct.hint.failed} of ${ct.hint.tried}.`, to: "#/failures/complexity" });
  if (fix) findings.push({ tone: "info", t: "The one-shot thesis fix has fired on real data", p: `In ${String(fix.run_label).replace(/^Live run/, "the live run of")} the critic found a fixable ${fix.kind} error in “${fix.original_name}”, the agent revised it, and the critic ${fix.second_verdict === "approve" ? "approved" : "rejected"} the new version.${fix.t != null ? ` Its backtest then gave t = ${fmt.n(fix.t, 2)}.` : ""}`, to: href.cand(fix.run, fix.id) });
  if (dup.length) findings.push({ tone: "warn", t: "The current limit: the critic calls new ideas near-duplicates", p: `Under the 5-day protocols, ${dup.length} of ${rej.length} thesis rejections were for near-duplication. The critic treats exposure to another market series as the same design. Whether to keep it this strict is an open decision.`, to: "#/failures/dupes" });

  const steps = [
    ["How it changed", "The starting point and eight changes, each tested on a fresh batch of ideas.", "#/story/journey"],
    ["Design", "Four language-model agents, the rules they cannot change, and what was added along the way.", "#/design"],
    ["Runs", "Every run, grouped by protocol.", "#/runs"],
    ["The closest idea", closest ? `${closest.name}: the near miss.` : "The best candidate so far.", closest ? href.cand(closest.run, closest.id) : "#/runs"],
    ["Failure lab", "What went wrong, the diagnosis, and what changed in the system.", "#/failures"],
    ["Trust tests", "Can noise or planted look-ahead bugs get through, under each protocol?", "#/trust"],
    ["Open decisions", "What is still unproven, and the choices waiting on you.", "#/failures/dupes"],
  ];
  const caveats = [
    "Survivorship bias: the universe is today's S&P 500, so delisted names are missing.",
    "Free Yahoo daily bars and free FRED and Yahoo market series stand in for production data. Costs are a flat 5 bps, with no market impact or borrow.",
    "Small samples: 8 ideas per run, and one or two runs per stage. Treat every comparison as an anecdote, not a statistic.",
    `Gates were fixed before any result and checked against 600 noise signals under each protocol. But every protocol reuses the same 2013-2018 development data, now looked at by ${tested} backtests, and the gates do not adjust for that (revision #2 is still open).`,
    "The language model's training data may overlap the sample period.",
  ];

  const jRows = J.map(st => ({ label: st.short, dots: (st.stats.dots || []).map(d => ({ v: d.t, color: (d.net_sharpe || 0) > 0 ? C.s3 : C.muted, tip: `${d.name}\n${d.run_label}, ${d.id}\nt = ${fmt.n(d.t, 2)}, net Sharpe ${fmt.sg(d.net_sharpe, 2)}` })) }));
  const jT = [].concat(...J.map(st => (st.stats.dots || []).map(d => d.t))).filter(x => x != null);
  const jlo = Math.floor(Math.min(-3, ...jT)), jhi = Math.ceil(Math.max(gate + 0.5, ...jT));
  const jfig = figure({
    title: "Development t-statistic of every backtested idea, stage by stage", sub: "One dot per idea; hover for its name. The dark line is the gate.",
    svg: strip({ rows: jRows, lo: jlo, hi: jhi, gate, w: 760, aria: "Development t-statistics by stage" }),
    legend: [{ label: "Made money after costs (net Sharpe above zero)", color: C.s3 }, { label: "Did not", color: C.muted }],
    table: { head: ["Stage", "Run", "Idea", "t", "Net Sharpe"], rows: [].concat(...J.map(st => (st.stats.dots || []).map(d => [st.short, d.run_label, d.id + " " + d.name, fmt.n(d.t, 2), fmt.sg(d.net_sharpe, 2)]))) },
  });
  const jlist = `<ol class="journey">${J.map(st => {
    const g = st.stats, b = g.best_open;
    return `<li class="${esc(st.status)}"><span class="jn" aria-hidden="true">${esc(STAGE_CODE[st.key] || "")}</span><div>
      <div class="jhead"><h3>${esc(st.label)}</h3>${(STATUS_CHIP[st.status] || (() => ""))()}${st.protocols.map(protoChip).join("")}</div>
      <p><b>Changed.</b> ${esc(st.changed)}</p><p><b>What happened.</b> ${esc(st.learned)}</p>
      <div class="jstats">${g.n} ideas, ${g.backtested} backtested (${fmt.pct(g.n ? g.backtested / g.n : null)}), ${g.net_pos} made money after costs, best t ${b ? `<a href="${href.cand(b.run, b.id)}">${fmt.n(b.t, 2)}</a>` : "–"}${g.dev_pass ? `, ${g.dev_pass} passed development` : ""}. Runs: ${st.runs.map(r => `<a href="${href.run(r)}">${esc(r)}</a>`).join(", ")}${st.flag ? `. Switch: <span class="mono">${esc(st.flag)}</span>` : ""}${st.rev && st.rev.length ? `. Revision ${st.rev.map(n => "#" + n).join(", ")}` : ""}</div></div></li>`;
  }).join("")}</ol>`;

  const segs = [["all", "All real runs"], ["p0.1", "1-day"], ["p0.2", "5-day"], ["p0.3", "5-day + data"], ["p0.4", "5-day smoothed"], ["null", "Null world"]].filter(([k]) => k === "all" || k === "null" || o.funnels[k]);
  const html = `
    <h1 class="title">An AI research loop that is built to distrust its own ideas</h1>
    <p class="lede">It proposes cross-sectional equity signals, lets a second agent attack the thesis, writes the code, and then makes deterministic code run every test. It was then changed one step at a time, each step tested on a fresh batch of ideas. Nothing is deleted, least of all the failures.</p>
    <div class="grid g-main">
      <div>
        <section class="panel"><div class="panel-head"><h2>The result so far</h2>${Notes.btn(noteT("page", "story-result", "Story: the result so far", "#/story"))}</div>
          <p style="font-size:1.05rem;margin:6px 0 0">${result}</p></section>
        <section class="panel"><div class="panel-head"><div><h2>A suggested path through this demo</h2><p class="sub">Each step is one screen.</p></div></div>
          <ol class="path">${steps.map(s => `<li><div><a class="t" href="${s[2]}">${esc(s[0])}</a><p>${esc(s[1])}</p></div></li>`).join("")}</ol></section>
      </div>
      <section class="panel" id="funnel-panel"><div class="panel-head"><div><h2>Where the ideas went</h2><p class="sub" id="funnel-sub"></p></div>${Notes.btn(noteT("fig", "funnel", "Figure: idea funnel", "#/story"))}</div>
        <div class="seg" style="margin-bottom:12px" id="funnel-seg">${segs.map(([k, l]) => `<button data-g="${k}" aria-pressed="${k === "all"}">${esc(l)}</button>`).join("")}</div>
        <div id="funnel-fig"></div></section>
    </div>
    ${section({ id: "journey", title: "How the system changed, and what each change did", sub: "In the order it happened. Text is from the revision log; the numbers under each step are computed from the run files.", chips: o.journal_url ? `<a class="chip plain" href="${esc(o.journal_url)}" target="_blank" rel="noopener">Full project journal</a>` : "", note: noteT("section", "story-journey", "Story: how the system changed", "#/story"), body: jfig + `<hr class="rule">` + jlist })}
    ${section({ title: "What the system caught", sub: "Numbers come from the run files and the revision log.", note: noteT("page", "story-findings", "Story: what the system caught", "#/story"), body: `<div class="findings">${findings.map(x => `<div class="finding"><span class="ic ${x.tone}">${TONE_ICON[x.tone]}</span><div><b>${esc(x.t)}</b><p>${esc(x.p)}</p></div><a href="${x.to}">See it</a></div>`).join("")}</div>` })}
    <section class="panel flat"><h3>Read this before quoting any number</h3><ul style="margin:6px 0 0;padding-left:18px;color:var(--ink2);font-size:0.92rem">${caveats.map(c => `<li>${esc(c)}</li>`).join("")}</ul><p class="sub" style="margin:10px 0 0">Full list: <a href="#/docs/SCOPE">Scope and assumptions</a>. Data lives in <span class="mono">${esc(o.lab_dir)}</span>.</p></section>`;

  return {
    html, note: noteT("page", "story", "Page: Story", "#/story"),
    after(el) {
      const pf = k => o.funnels[k] || { runs: [], funnel: fr };
      const groups = {
        all: { f: fr, sub: `${real.runs.length} real runs under all three protocols, including the three ablation arms.`, label: "All real runs" },
        "p0.1": { f: pf("p0.1").funnel, sub: `${pf("p0.1").runs.length} runs at the 1-day horizon: the starting point, the ablations and Stages 1 to 3.`, label: "1-day" },
        "p0.2": { f: pf("p0.2").funnel, sub: `${pf("p0.2").runs.length} runs at the 5-day horizon on prices and volumes: Stages 4 and 5a.`, label: "5-day" },
        "p0.3": { f: pf("p0.3").funnel, sub: `${pf("p0.3").runs.length} runs at the 5-day horizon with public market data: Stage 5b, cards v2 and live runs.`, label: "5-day + data" },
        "p0.4": { f: pf("p0.4").funnel, sub: `${pf("p0.4").runs.length} runs under protocol v0.4: the 5-day book with smoothed weights and a net P&L significance gate.`, label: "5-day smoothed" },
        null: { f: nul.funnel, sub: `${nul.runs.length} runs where forward returns were shuffled across stocks. There was nothing real to find.`, label: "Null world" },
      };
      const draw = g => {
        $("#funnel-fig").innerHTML = funnelChart(groups[g].f, { lock: true, aria: "Funnel for " + groups[g].label });
        $("#funnel-sub").textContent = groups[g].sub;
        $$("#funnel-seg button", el).forEach(b => b.setAttribute("aria-pressed", String(b.dataset.g === g)));
      };
      $("#funnel-seg").onclick = e => { const b = e.target.closest("button"); if (b) draw(b.dataset.g); };
      draw("all");
      if (anchor === "journey") { const j = document.getElementById("journey"); if (j) setTimeout(() => j.scrollIntoView({ behavior: "smooth", block: "start" }), 60); }
    },
  };
};

/* ================================================================== DESIGN */
const NODES = [
  { id: "hyp", lines: ["Hypothesis", "agent"], kind: "llm", role: "hypothesis", does: "Proposes one new signal idea at a time. Every idea needs a mechanism, a counterparty, a reason the edge could persist, where it should be strongest and weakest, and what would prove it wrong.", inp: "Scope and timing contract, the feature dictionary, research memory (every idea tried in this run and, with memory on, in earlier runs, with why each failed), and up to six paper cards.", out: "A structured thesis: name, mechanism, counterparty and limits, falsifier, expected turnover.", decides: "Nothing. It can only propose." },
  { id: "crit", lines: ["Thesis", "critic"], kind: "llm", role: "critic_thesis", does: "Reads the thesis before any code exists. Under prompt v2 it rejects only for a named defect: the mechanism contradicts the direction, merely restates the pattern, cannot be built from the features, or duplicates memory. Under protocol v0.3 it also sees the operator list, and a rejection for a fixable sign or formula error goes back to the Hypothesis agent once.", inp: "The thesis and research memory.", out: "Approve or reject, with other worries recorded as warnings.", decides: "Can stop an idea early. Cannot approve a result." },
  { id: "impl", lines: ["Implementer", ""], kind: "llm", role: "implement", does: "Turns the approved thesis into one short function, compute_signal(f, ops), written in a restricted operator language. If the checks fail it gets the error and retries, up to two repairs. Under v0.2 and v0.3 it is told the real 150-node limit, and output that scores almost no stocks also counts as an error.", inp: "Approved thesis, code contract, operator documentation, and the last error when repairing.", out: "The code plus a plain-language formula that must match it.", decides: "Nothing. Its output is checked by code." },
  { id: "safe", lines: ["Safety", "checks"], kind: "code", does: "A static check for look-ahead idioms and complexity, then a run in a subprocess with no API keys, then a causality replay: past scores must not change when the future is removed.", inp: "The implementer's code.", out: "Valid and causal, or an error that goes back to the implementer.", decides: "Invalid code never reaches a backtest." },
  { id: "bt", lines: ["Backtest", "and gates"], kind: "code", does: "Rank IC with a Newey-West t-statistic, quintile returns, a dollar-neutral long-short portfolio net of costs, turnover, and a bootstrap interval. The gates were fixed before any result was seen. Under v0.2 and v0.3 the label is the 5-day return and the book overlaps: a fifth of it is re-formed each day.", inp: "Scores, on development data only (2013-2018).", out: "Metrics and a pass or fail against each gate.", decides: "Pass or fail. The language model cannot override it." },
  { id: "res", lines: ["Results", "critic"], kind: "llm", role: "critic_results", does: "Interprets the numbers the code produced: leakage-like symptoms, one-year concentration, cost sensitivity, and whether the evidence supports the stated thesis.", inp: "The metrics bundle and the thesis. It never recomputes anything.", out: "A diagnosis and a recommendation: retain, revise or reject.", decides: "Recommends only. Gate pass or fail is decided by code." },
  { id: "val", lines: ["Validation", ""], kind: "code", does: "Runs the same gates on 2019-2021 data the idea was never tuned on. Each look is counted against a budget.", inp: "A candidate that passed the development gates.", out: "Pass or fail on out-of-sample data.", decides: "Pass or fail by the gates." },
  { id: "hold", lines: ["Holdout", "2022+"], kind: "locked", does: "Never loaded by the research loop. Opened once, for a validated candidate, behind an explicit confirmation phrase, once per protocol hash.", inp: "A validated candidate and the frozen protocol.", out: "One final number, not a tuning signal.", decides: "Nothing yet. It is sealed." },
];

function archSvg() {
  const W = 1110, nw = 118, nh = 92, gap = 23, y0 = 58;
  let s = `<svg viewBox="0 0 ${W} 262" role="img" aria-label="Pipeline of agents and code checks" style="min-width:880px">`;
  s += `<g class="ax"><text class="lbl" x="2" y="22"><tspan style="fill:var(--llm);font-weight:700">■</tspan>  language model</text><text class="lbl" x="150" y="22"><tspan style="fill:var(--code);font-weight:700">■</tspan>  deterministic code</text><text class="lbl" x="316" y="22"><tspan style="fill:var(--locked);font-weight:700">□</tspan>  sealed</text></g>`;
  NODES.forEach((n, i) => {
    const x = 2 + i * (nw + gap), col = n.kind === "llm" ? "var(--llm)" : n.kind === "code" ? "var(--code)" : "var(--locked)";
    s += `<g class="node-hit" tabindex="0" role="button" data-node="${n.id}" aria-label="${esc(n.lines.join(" "))}">`;
    s += `<rect class="card" x="${x}" y="${y0}" width="${nw}" height="${nh}" rx="4" ${n.kind === "locked" ? 'stroke-dasharray="5 4"' : ""}/>`;
    s += `<rect x="${x}" y="${y0}" width="${nw}" height="5" fill="${col}" rx="2"/>`;
    s += `<text x="${x + 12}" y="${y0 + 32}" class="lbl strong" style="font-size:13px">${esc(n.lines[0])}</text><text x="${x + 12}" y="${y0 + 49}" class="lbl strong" style="font-size:13px">${esc(n.lines[1])}</text>`;
    s += `<text x="${x + 12}" y="${y0 + 78}" class="lbl sm">${n.kind === "llm" ? "language model" : n.kind === "code" ? "code" : "sealed"}</text>`;
    s += `<text x="${x + nw - 12}" y="${y0 + 78}" class="lbl sm" text-anchor="end">${i + 1}</text></g>`;
    if (i < NODES.length - 1) { const ax = x + nw + 3; s += `<path d="M${ax} ${y0 + nh / 2} h${gap - 8}" stroke="var(--ink2)" stroke-width="1.5" fill="none"/><path d="M${ax + gap - 8} ${y0 + nh / 2 - 4} l5 4 l-5 4 z" fill="var(--ink2)"/>`; }
  });
  const lastX = 2 + 6 * (nw + gap) + nw / 2;
  s += `<g class="ax"><path d="M${lastX} ${y0 + nh + 6} v20 h-${lastX - 60} v-22" stroke="var(--ink2)" stroke-width="1.5" fill="none" stroke-dasharray="4 3"/><path d="M56 ${y0 + nh + 8} l4 -6 l4 6 z" fill="var(--ink2)"/>`;
  s += `<text class="lbl" x="${(lastX + 60) / 2}" y="${y0 + nh + 44}" text-anchor="middle">Results and lessons go into research memory, and the next idea is written with them in view</text>`;
  s += `<line x1="2" x2="${2 + 6 * (nw + gap) + nw}" y1="${y0 + nh + 66}" y2="${y0 + nh + 66}" stroke="var(--axis)"/>`;
  s += `<text class="lbl strong" x="2" y="${y0 + nh + 86}">Planner rules, no language model:</text><text class="lbl" x="214" y="${y0 + nh + 86}">bounded repairs · one revision per idea · duplicate skipping · validation-look budget · quarantine of too-good-to-be-true signals · stopping</text></g>`;
  return s + "</svg>";
}

Pages.design = async () => {
  const [o, c1, c2] = await Promise.all([api("overview"), api("candidate?run=abl_multi&id=C001").catch(() => null), api("candidate?run=abl_nocritic&id=C008").catch(() => null)]);
  const cfg = o.config || {}, g = cfg.gates || {}, gd = g.dev || {}, gv = g.validation || {}, bd = cfg.budgets || {}, sp = cfg.splits || {}, sc = cfg.scope || {};
  const rows = (arr) => arr.map(r => `<tr><td>${esc(r[0])}</td><td class="r">${esc(r[1])}</td></tr>`).join("");
  const rules = section({
    title: "Rules the agents cannot change", sub: "Frozen in the protocol before results were seen. Changing any of them creates a new protocol version.", note: noteT("section", "design-rules", "Design: frozen rules", "#/design"),
    body: `<div class="grid g3">
      <div><h3>Development gates (2013-2018)</h3><table class="tbl"><tbody>${rows([["Coverage of stock-days", "≥ " + fmt.pct(gd.min_coverage)], ["Mean rank IC", "> " + gd.min_mean_ic], ["Newey-West t-statistic", "≥ " + gd.min_ic_tstat_nw], ["Net Sharpe after costs", "> " + gd.min_net_sharpe], ["Turnover per day", "≤ " + gd.max_mean_daily_turnover], ["Formula size (code nodes)", "≤ " + gd.max_complexity_nodes], ["Too good to be true (quarantine)", "IC > " + gd.max_plausible_ic]])}</tbody></table></div>
      <div><h3>Validation gates (2019-2021)</h3><table class="tbl"><tbody>${rows([["Mean rank IC", "> " + (gv.min_mean_ic == null ? "–" : gv.min_mean_ic)], ["Newey-West t-statistic", "≥ " + gv.min_ic_tstat_nw], ["Net Sharpe after costs", "> " + gv.min_net_sharpe], ["Looks allowed", bd.max_validation_accesses]])}</tbody></table>
        <h3 style="margin-top:14px">Timing</h3><p class="sub" style="margin:0">Score uses data to the close of day t. Trade at the open of t+1. The label is open(t+1) to open(t+2) under v0.1, and open(t+1) to open(t+6) under v0.2 and v0.3. One-way cost ${esc((cfg.costs || {}).one_way_bps)} bps. Universe: top ${esc((sc.universe || {}).size)} liquid names, re-ranked daily.</p></div>
      <div><h3>Budget per run</h3><table class="tbl"><tbody>${rows([["New ideas", bd.max_new_ideas], ["Revisions per idea", bd.max_revisions_per_lineage], ["Code repairs per idea", bd.max_repairs_per_candidate], ["Tokens", fmt.int(bd.max_total_tokens)], ["Tool calls", bd.max_tool_calls], ["Minutes", bd.max_runtime_minutes]])}</tbody></table>
        <h3 style="margin-top:14px">Data splits</h3><p class="sub" style="margin:0">Development ${esc((sp.dev || [])[0])} to ${esc((sp.dev || [])[1])}. Validation ${esc((sp.validation || [])[0])} to ${esc((sp.validation || [])[1])}. Holdout from ${esc((sp.holdout || [])[0])}, never loaded by the loop. Purge between splits: ${Object.entries(o.protocols || {}).map(([k, p]) => esc(p.purge_days) + " days under v" + esc(k)).join(", ") || esc(sp.purge_days) + " days"}.</p></div></div>`,
  });
  const PR = o.protocols || {};
  const protos = section({
    title: "Four versions of the test protocol", sub: "Each version was frozen before any real idea was scored under it, after a placebo check. The IC gate values are the same in all four: dev t ≥ " + GATE.dev + ", validation t ≥ " + GATE.val + (GATE.dev !== 2.5 ? ". Runs made before 25 Oct 2026 were judged at 2.5 and 1.5." : "."), note: noteT("section", "design-protocols", "Design: protocol versions", "#/design"),
    body: `<div class="scroll-x"><table class="tbl"><thead><tr><th>Protocol</th><th>Predicts</th><th>Book</th><th class="r">Purge</th><th class="r">Newey-West lag</th><th>Extra data</th><th class="r">Gates: IC t dev / validation (net P&L t)</th><th>How to run it</th></tr></thead><tbody>${Object.entries(PR).map(([k, p]) => { const h = p.horizon_days || 1, gg = p.gates || {}; return `<tr><td class="name">${esc(p.label)}</td><td>${h === 1 ? "next-day return, open(t+1) to open(t+2)" : `${h}-day return, open(t+1) to open(t+${h + 1})`}</td><td>${h === 1 ? "whole book re-formed every day" : `overlapping: a fifth re-formed each day, each slice held ${h} days`}</td><td class="r">${esc(p.purge_days)} days</td><td class="r">${esc(p.nw_lag)}</td><td>${p.extended ? "33 public market features" : "none"}</td><td class="r">${esc(((gg.dev || {}).min_ic_tstat_nw))} / ${esc(((gg.validation || {}).min_ic_tstat_nw))}${(gg.dev || {}).min_net_pnl_tstat != null ? ` (P&L t ${esc((gg.dev || {}).min_net_pnl_tstat)} / ${esc((gg.validation || {}).min_net_pnl_tstat)})` : ""}</td><td class="mono" style="font-size:0.82rem">${k === "0.1" ? "default" : "--config " + esc(p.file)}</td></tr>`; }).join("")}</tbody></table></div>`,
  });
  const ADDED = [
    ["Thesis critic v2", "Rejects only for a named defect; cost and familiarity become warnings.", "--critic-prompt v2", "default", "all three settings", 1],
    ["Memory across runs", "The idea agent sees every earlier idea and how it ended.", "--cross-memory", "live", "5-day settings", 3],
    ["Richer feedback", "Memory says why each idea failed: no signal, killed by costs, too few stocks.", "--rich-feedback", "live", "5-day settings", 4],
    ["Novelty check", "Flags a near-repeat of a past idea before the critic sees it, and asks for a different one.", "--novelty-check", "live", "5-day settings", 4],
    ["Batch ideas", "Sketch several ideas, screen them cheaply, develop the best.", "--batch-ideas", "hold", "no", null],
    ["More reasoning effort", "A higher reasoning-effort setting for the idea agent.", "--hyp-effort", "hold", "no", null],
    ["5-day protocol (v0.2)", "5-day label, overlapping book, 10-day purge, Newey-West lag 10. Same gates.", "--config config/protocol_v02.yaml", "optional", "5-day", 7],
    ["Code-size hint", "The implementer is told the real 150-node limit, and the repair message says what to cut.", "inside the v0.2 and v0.3 configs", "optional", "5-day settings", 8],
    ["Paper cards", "Six summaries of published anomalies per idea, from 54 cards, each with its history in this lab.", "--paper-cards 6", "live", "5-day settings", 9],
    ["Empty-output repair", "Code that scores under 10% of stocks goes back for repair instead of being discarded.", "inside the v0.2 and v0.3 configs", "optional", "5-day settings", 10],
    ["Public market data (v0.3)", "33 features from free FRED and Yahoo series. Run fetch-ext once to download them.", "--config config/protocol_v03.yaml", "optional", "5-day + public data", 11],
    ["Critic sees the operators", "The critic gets the operator list, so it stops calling buildable ideas infeasible.", "inside the v0.3 config", "optional", "5-day + public data", 12],
    ["Gates 2.33 and 1.64", "Dev t ≥ 2.33 (1% one-tailed) and validation t ≥ 1.64 (5% one-tailed), down from 2.5 and 1.5. Chosen after seeing results, so earlier runs keep the gates they were judged at.", "gates in the three configs", "default", "all three settings", 15],
    ["Smoothed book (v0.4)", "Target weights are smoothed over time (half-life 3 days) before trading, about half the turnover on random signals.", "--config config/protocol_v04.yaml", "optional", "5-day, smoothed", 17],
    ["Net P&L t gate (v0.4)", "The strategy's own daily net P&L must be significant: Newey-West t at least 1.64 on dev and 1.28 on validation, on top of the IC gate.", "inside the v0.4 config", "optional", "5-day, smoothed", 16],
    ["One-shot thesis fix", "A rejection for a fixable sign or formula error goes back to the idea agent once.", "inside the v0.3 config", "optional", "5-day + public data", 13],
  ];
  const revS = n => { const r = (o.revisions || []).find(x => x.n === n); return r ? r.state : null; };
  const added = section({
    title: "Added along the way", sub: "Every change was built in a dev copy, tested on a new batch of ideas, and promoted only after approval. Two were not promoted.", note: noteT("section", "design-added", "Design: what was added", "#/design"),
    body: `<div class="scroll-x"><table class="tbl"><thead><tr><th>Part</th><th>What it does</th><th>Switch</th><th>Status</th><th>Used by Run live</th></tr></thead><tbody>${ADDED.map(a => `<tr><td class="name">${esc(a[0])}${a[5] ? `<span class="sm"><a href="#/failures/revisions">revision #${a[5]}</a></span>` : ""}</td><td>${esc(a[1])}</td><td class="mono" style="font-size:0.82rem">${esc(a[2])}</td><td>${a[3] === "hold" ? chip("On hold, dev copy only", "warn") : revS(a[5]) === "proposed" ? chip("Built in dev, awaiting approval", "warn") : revS(a[5]) === "applied" || a[5] == null ? chip(a[3] === "optional" ? "Live, inside a protocol" : a[3] === "default" ? "Live, the default" : "Live, off by default in the CLI", "good") : chip("Check the revision log", "warn")}</td><td>${esc(a[4])}</td></tr>`).join("")}</tbody></table></div>`,
  });
  const html = `
    <h1 class="title">How it works</h1>
    <p class="lede">Language models do the thinking that needs judgement. Code does everything that has to be right: the arithmetic, the gates, the budgets and the audit trail. Click any step.</p>
    ${section({ title: "The loop", sub: "Eight steps, in order. Violet steps are language models; dark steps are deterministic code.", note: noteT("section", "design-loop", "Design: the loop", "#/design"), body: `<div class="scroll-x">${archSvg()}</div><div id="node-detail" style="margin-top:16px"></div>` })}
    ${section({
      title: "Task specification", sub: "What goes in, and what one finished output looks like.", note: noteT("section", "design-taskspec", "Design: task specification", "#/design"),
      body: `<div class="grid g2"><div><h3>In</h3><ul class="ink2" style="margin:0;padding-left:18px"><li>A feature dictionary of daily adjusted price and volume panels. Under protocol v0.3, also 33 market-wide features from free public data: the VIX family, rates and the yield curve, credit spreads, the dollar, oil, and ETF and sector returns. No fundamentals, news or ticker names are visible to the code.</li><li>The scope and timing contract below.</li><li>Research memory: every idea tried so far and what was learned, including earlier runs when memory is on.</li><li>Up to six paper cards: short summaries of published anomalies, each with what it already produced in this lab.</li><li>A finite token and tool-call budget.</li></ul></div>
      <div><h3>Out: one candidate record</h3><ul class="ink2" style="margin:0;padding-left:18px"><li><b>Economic thesis</b>: mechanism, counterparty, limits to arbitrage, where it should and should not work, what would falsify it.</li><li><b>Signal code</b>: one function that gives every stock one score per day.</li><li><b>Evidence</b>: development and validation metrics against every gate.</li><li><b>Verdict and diagnosis</b>, with the full language-model audit trail. Failures are kept.</li></ul></div></div>`,
    })}
    ${rules}
    ${protos}
    ${added}`;
  return {
    html, note: noteT("page", "design", "Page: Design", "#/design"),
    after(el) {
      const rt = o.role_tokens || {};
      const show = id => {
        const n = NODES.find(x => x.id === id); if (!n) return;
        $$(".node-hit", el).forEach(g => g.classList.toggle("on", g.dataset.node === id));
        const rtk = n.role && rt[n.role] ? rt[n.role] : null;
        let ex = "";
        const th1 = c1 && c1.record.thesis, th8 = c2 && c2.record.thesis;
        if (n.id === "hyp" && th1) ex = `<b>${esc(th1.name)}</b><br>${esc((th1.thesis || "").slice(0, 380))}…`;
        if (n.id === "crit" && c1 && c1.record.thesis_review) ex = `<b>Verdict: ${esc(c1.record.thesis_review.verdict)}.</b> ${esc((c1.record.thesis_review.mechanism_assessment || "").slice(0, 380))}…`;
        if (n.id === "impl" && c2 && c2.code) ex = `<pre class="code">${esc(c2.code)}</pre>`;
        if (n.id === "safe" && c2) { const v = c2.record.validator || {}, vt = c2.record.vet || {}; ex = `Causality replay at ${((v.causality_replay || {}).cuts || []).length} cut dates: <b>${(v.causality_replay || {}).passed ? "no past score changed" : "FAILED"}</b>. Formula size ${esc(vt.n_nodes)} nodes (cap ${esc(gd.max_complexity_nodes)}). Features used: ${esc((vt.features_used || []).join(", "))}. Operators: ${esc((vt.ops_used || []).join(", "))}.`; }
        if (n.id === "bt" && c2) { const gdv = c2.record.gates_dev || {}, ch = gdv.checks || {}; ex = `<table class="tbl"><tbody>${Object.entries(ch).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="r">${fmt.n(v.value, 3)}</td><td class="r">gate ${esc(v.threshold)}</td><td>${v.pass ? chip("pass", "good") : chip("fail", "bad")}</td></tr>`).join("")}</tbody></table>`; }
        if (n.id === "res" && c1 && c1.record.critic_results) ex = `<b>Diagnosis: ${esc(String(c1.record.critic_results.diagnosis || "").replace("_", " "))}.</b> ${esc((c1.record.critic_results.assessment || "").slice(0, 420))}…`;
        if (n.id === "val" && c2 && c2.record.validation) { const vm = c2.record.validation.metrics || {}; ex = `The momentum idea on validation data: t = <b>${fmt.n(vm.ic_tstat_nw, 2)}</b> (gate ${esc(gv.min_ic_tstat_nw)}), net Sharpe <b>${fmt.n(vm.net_sharpe, 2)}</b>. <a href="${href.cand("abl_nocritic", "C008")}">Open that candidate</a>.`; }
        if (n.id === "hold") ex = `<a href="#/holdout">See the holdout status</a>`;
        $("#node-detail", el).innerHTML = `<div class="panel" style="background:var(--wash);margin:0"><div class="panel-head"><div><h3 style="font-size:1.1rem">${esc(n.lines.join(" ").trim())}</h3></div><div class="chips">${chip(n.kind === "llm" ? "Language model" : n.kind === "code" ? "Deterministic code" : "Sealed", n.kind === "llm" ? "llm" : "")}${rtk ? plainChip(fmt.int(rtk.calls) + " calls · " + fmt.k(rtk.tokens_in + rtk.tokens_out) + " tokens across real runs") : ""}</div></div>
          <p style="margin:6px 0 10px">${esc(n.does)}</p>
          <dl class="kv"><dt>Reads</dt><dd>${esc(n.inp)}</dd><dt>Produces</dt><dd>${esc(n.out)}</dd><dt>Decides</dt><dd>${esc(n.decides)}</dd></dl>
          ${ex ? `<hr class="rule"><div class="sub" style="margin-bottom:6px">A real example from the runs</div><div style="font-size:0.92rem;max-width:90ch">${ex}</div>` : ""}</div>`;
      };
      el.addEventListener("click", e => { const g = e.target.closest(".node-hit"); if (g) show(g.dataset.node); });
      el.addEventListener("keydown", e => { const g = e.target.closest && e.target.closest(".node-hit"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); show(g.dataset.node); } });
      show("hyp");
    },
  };
};

/* ================================================================== RUNS */
Pages.runs = async () => {
  const o = await api("overview");
  const J = o.journey || [], ST = {}; J.forEach(s => { ST[s.key] = s; });
  const order = id => { const i = J.findIndex(s => s.runs.includes(id)); return i < 0 ? 99 : i; };
  const groups = [
    ["p0.1", "1-day horizon (v0.1)", "Predict next-day returns; the whole book is re-formed every day. The starting point and Stages 1 to 3.", r => r.kind === "real" && r.protocol === "0.1"],
    ["ablation", "Ablations (1-day)", "Same model, same budget, one part of the system changed.", r => r.kind === "ablation"],
    ["p0.2", "5-day horizon (v0.2)", "Predict 5-day returns with an overlapping book, so a fifth of the book trades each day. Stages 4 and 5a.", r => r.kind === "real" && r.protocol === "0.2"],
    ["p0.3", "5-day + public market data (v0.3)", "v0.2 plus 33 features from free public data. Stage 5b, paper cards v2 and live runs.", r => r.kind === "real" && r.protocol === "0.3"],
    ["p0.4", "5-day, smoothed book + P&L gate (v0.4)", "v0.3 with weights smoothed over time (cheaper to trade) and an extra gate on the strategy's own net P&L. Optional protocol since 25 Oct.", r => r.kind === "real" && r.protocol === "0.4"],
    ["placebo", "Null-world runs", "Forward returns shuffled across stocks. Anything the system finds here is a false discovery.", r => r.kind === "placebo"],
    ["mock", "Mock runs", "Scripted demo. Not evidence of anything.", r => r.kind === "mock"],
  ];
  const wf = r => r.workflow === "single_agent" ? "single agent" : r.workflow === "multi_agent_no_critic" ? "no critics" : "multi-agent";
  const body = groups.map(([k, title, sub, test]) => {
    const rs = o.runs.filter(test).sort((a, b) => order(a.id) - order(b.id) || String(a.created || a.id).localeCompare(String(b.created || b.id))); if (!rs.length) return "";
    return section({
      title, sub, note: noteT("group", "runs-" + k, "Runs: " + title, "#/runs"), body: `<div class="scroll-x"><table class="tbl"><thead><tr><th>Run</th><th>Setup</th><th class="r">Ideas</th><th class="r">Backtested</th><th class="r">Passed dev</th><th>Outcomes</th><th class="r">Tokens</th></tr></thead><tbody>
      ${rs.map(r => `<tr class="click" data-go="${href.run(r.id)}"><td class="name"><a href="${href.run(r.id)}">${esc(r.label)}</a><span class="sm mono">${esc(r.id)}</span></td>
        <td><div class="chips">${r.stage && ST[r.stage] ? plainChip(ST[r.stage].short) : r.id.startsWith("live_") ? plainChip("Run live") : ""}${plainChip(wf(r))}${r.critic_prompt && r.critic_prompt !== "off" ? plainChip("critic " + r.critic_prompt) : ""}${r.human_gate ? plainChip("human gate") : ""}</div>${(r.features || []).length ? `<span class="sm">${esc(r.features.join(", "))}</span>` : ""}</td>
        <td class="r">${r.new_ideas}</td><td class="r">${r.funnel[3].n}</td><td class="r">${r.funnel[4].n}</td><td data-oc="${esc(r.id)}"></td><td class="r">${fmt.k(r.tokens)}</td></tr>`).join("")}</tbody></table></div>`,
    });
  }).join("");
  return {
    html: `<h1 class="title">Runs</h1><p class="lede">Every run the loop has made, grouped by the version of the test protocol it ran under. Each idea is a row inside its run, kept even when it failed.</p>${body}<div class="sub">Outcome colours: ${OUTCOMES.map(o => `<span style="white-space:nowrap"><i style="display:inline-block;width:9px;height:9px;border-radius:2px;background:${o.color};margin-right:5px"></i>${esc(o.label)}</span>`).join(" &nbsp; ")}</div>`,
    note: noteT("page", "runs", "Page: Runs", "#/runs"),
    async after(el) {
      el.addEventListener("click", e => { if (e.target.closest("a")) return; const tr = e.target.closest("tr[data-go]"); if (tr) location.hash = tr.dataset.go; });
      for (const r of o.runs) { const cell = el.querySelector(`[data-oc="${r.id}"]`); if (!cell) continue; try { const d = await api("run?id=" + encodeURIComponent(r.id)); cell.innerHTML = outcomeBar(d.candidates, 220); } catch (e) { /* skip */ } }
    },
  };
};

Pages.run = async (rid) => {
  const d = await api("run?id=" + encodeURIComponent(rid));
  const r = d.run, m = d.manifest, c = d.candidates, lim = r.limits || {};
  const tot = (r.by_role && Object.values(r.by_role)) || [];
  const roleSegs = Object.entries(r.by_role || {}).map(([k, v]) => ({ value: v.tokens_in + v.tokens_out, label: (ROLE[k] || { label: k }).label, color: (ROLE[k] || { color: C.muted }).color, show: fmt.int(v.tokens_in + v.tokens_out) + " tokens, " + v.calls + " calls" }));
  const meter = (label, used, limit, show) => `<div class="meter-row"><span>${esc(label)}</span><div class="meter"><i style="width:${limit ? Math.min(100, (used / limit) * 100) : 0}%"></i></div><span>${esc(show)}</span></div>`;
  const maxTok = Math.max(1, ...c.map(x => x.tokens || 0));
  const html = `
    <div class="crumbs"><a href="#/runs">Runs</a> / ${esc(r.label)}</div>
    <div class="panel-head"><h1 class="title sm">${esc(r.label)}</h1>${Notes.btn(noteT("run", r.id, "Run: " + r.label, href.run(r.id)))}</div>
    <div class="chips" style="margin-bottom:10px">${kindChip(r.kind)}${protoChip(r.protocol)}${plainChip(r.workflow || "")}${r.critic_prompt && r.critic_prompt !== "off" ? plainChip("thesis critic " + r.critic_prompt) : plainChip("critics off")}${r.human_gate ? plainChip("human gate on") : ""}${r.holdout_touched ? chip("holdout touched", "bad") : chip("holdout sealed", "good")}</div>
    <p class="lede" style="margin-bottom:${(r.features || []).length ? 4 : 16}px">${esc(r.blurb)}</p>${(r.features || []).length ? `<p class="sub" style="margin-bottom:16px">Switched on: ${esc(r.features.join(", "))}.</p>` : ""}
    ${r.kind === "placebo" ? `<div class="callout warn"><b>Null-world run.</b> Forward returns were shuffled across stocks, so there is nothing real to find. A pass here would be a false discovery.</div>` : ""}
    <div class="facts"><div class="fact"><b>${r.new_ideas}</b><span>new ideas${r.n_candidates > r.new_ideas ? ` (+${r.n_candidates - r.new_ideas} revision)` : ""}</span></div><div class="fact"><b>${r.funnel[3].n}</b><span>backtested</span></div><div class="fact"><b>${r.funnel[4].n}</b><span>passed development</span></div><div class="fact"><b>${r.funnel[5].n}</b><span>passed validation</span></div><div class="fact"><b>${fmt.k(r.tokens)}</b><span>tokens</span></div><div class="fact"><b>${fmt.dur(r.elapsed_sec)}</b><span>wall time</span></div></div>
    ${section({
      title: "Ideas in this run", sub: "Click a row for the thesis, the code, the evidence and the reason it passed or failed.", note: noteT("run", r.id + "-ideas", "Run ideas: " + r.label, href.run(r.id)),
      body: `<div class="scroll-x"><table class="tbl"><thead><tr><th>#</th><th>Idea</th><th>What happened</th><th class="r">Dev t</th><th class="r">Net Sharpe</th><th class="r">Val t</th><th class="r">Tokens</th></tr></thead><tbody>
      ${c.map(x => `<tr class="click" data-go="${href.cand(x.run, x.id)}"><td class="mono">${esc(x.id)}</td><td class="name"><a href="${href.cand(x.run, x.id)}">${esc(x.name)}</a>${x.parent_id ? `<span class="sm">revision of ${esc(x.parent_id)}</span>` : ""}<span class="sm" style="font-weight:400">${esc(x.headline)}</span></td><td>${outcomeChip(x)}</td>
        <td class="r">${tstat(x.dev && x.dev.t, GATE.dev)}</td><td class="r">${x.dev ? fmt.sg(x.dev.net_sharpe, 2) : "–"}</td><td class="r">${tstat(x.val && x.val.t, GATE.val)}</td><td class="r">${fmt.k(x.tokens)}</td></tr>`).join("")}</tbody></table></div>`,
    })}
    <div class="grid g2">
      ${section({
        title: "Where the budget went", sub: "Tokens by agent role, and how much of each limit this run used.", note: noteT("run", r.id + "-budget", "Run budget: " + r.label, href.run(r.id)),
        body: `${figure({ title: "Tokens by role", svg: stackBar(roleSegs, { w: 520, h: 26, inline: true, aria: "Tokens by role" }), legend: roleSegs.map(s => ({ label: s.label, color: s.color })), table: { head: ["Role", "Tokens"], rows: roleSegs.map(s => [s.label, s.show]) } })}
        <div style="margin-top:14px">${meter("Tokens", r.tokens, lim.tokens, fmt.k(r.tokens) + " of " + fmt.k(lim.tokens))}${meter("Time", r.elapsed_sec, (lim.seconds || 0), fmt.dur(r.elapsed_sec) + " of " + fmt.dur(lim.seconds))}${meter("Validation looks", r.val_accesses, lim.validation_accesses, r.val_accesses + " of " + lim.validation_accesses)}</div>`,
      })}
      ${section({
        title: "Spend per idea", sub: "Tokens per candidate, coloured by what happened to it.", note: noteT("run", r.id + "-spend", "Run spend: " + r.label, href.run(r.id)),
        body: `${figure({ title: "", svg: hbars({ rows: c.map(x => ({ label: x.id + "  " + x.name.slice(0, 18) + (x.name.length > 18 ? "…" : ""), value: x.tokens || 0, show: fmt.k(x.tokens), color: (OUTCOMES.find(o => o.key === outcomeKey(x)) || {}).color || C.muted })), aria: "Tokens per idea" }), table: { head: ["Idea", "Tokens"], rows: c.map(x => [x.id + " " + x.name, fmt.int(x.tokens)]) } })}${outcomeLegend()}`,
      })}
    </div>
    ${section({
      title: "Provenance", sub: "What this run was built from. Enough to reproduce it.", note: noteT("run", r.id + "-prov", "Run provenance: " + r.label, href.run(r.id)),
      body: `<dl class="kv"><dt>Created</dt><dd>${esc(m.created || "–")}</dd><dt>Protocol</dt><dd>${esc(m.protocol_version)} · config ${esc(m.config_hash)} · code ${esc(m.code_version)}</dd><dt>Data fingerprint</dt><dd class="mono">${esc(m.data_fingerprint)}</dd><dt>Data</dt><dd>${esc((m.provenance || {}).source || "–")}; ${esc(m.tickers)} tickers, ${esc(m.first_date)} to ${esc(m.last_date)}</dd><dt>Universe</dt><dd>${esc((m.provenance || {}).universe || "–")}</dd><dt>Known limitations</dt><dd>${esc((m.provenance || {}).known_limitations || "–")}</dd><dt>Model</dt><dd>${esc(Array.from(new Set(Object.values(m.models || {}))).join(", ") || "–")}</dd></dl>`,
    })}`;
  return { html, note: noteT("run", r.id, "Run: " + r.label, href.run(r.id)), after(el) { el.addEventListener("click", e => { if (e.target.closest("a")) return; const tr = e.target.closest("tr[data-go]"); if (tr) location.hash = tr.dataset.go; }); } };
};

/* ================================================================== CANDIDATE */
function gateMark(chk) { if (!chk) return ""; return chk.pass ? `<span style="color:var(--good-ink)" title="passes the gate">✓</span>` : `<span style="color:var(--bad-ink)" title="fails the gate">✕</span>`; }

Pages.cand = async (rid, cid) => {
  const d = await api(`candidate?run=${encodeURIComponent(rid)}&id=${encodeURIComponent(cid)}`);
  const L = d.light, R = d.record, th = R.thesis || {}, dev = (R.dev || {}).metrics, val = (R.validation || {}).metrics;
  const hz = (d.protocol || {}).horizon_days || 1;
  const gdev = (R.gates_dev || {}).checks || {}, gval = ((R.validation || {}).gates || {}).checks || {}, gcfg = d.gates_cfg || {};
  const tgt = noteT("cand", rid + "/" + cid, `Idea: ${L.name} (${rid} ${cid})`, href.cand(rid, cid));
  const verdictTone = L.tone === "neutral" ? "" : L.tone;

  const row = (label, a, b, fa, fb, ga, gb) => `<tr><td>${esc(label)}</td><td class="r">${a == null ? "–" : fa(a)} ${ga ? gateMark(ga) : ""}</td><td class="r">${val ? (b == null ? "–" : fb(b)) + " " + (gb ? gateMark(gb) : "") : '<span class="muted">not run</span>'}</td></tr>`;
  const cmp = dev ? `<div class="scroll-x"><table class="tbl"><thead><tr><th></th><th class="r">Development<br><span class="sm">2013-2018</span></th><th class="r">Validation<br><span class="sm">2019-2021</span></th></tr></thead><tbody>
    ${row("Mean rank IC", dev.ic_mean, val && val.ic_mean, x => fmt.n(x, 4), x => fmt.n(x, 4), gdev["mean_ic>min"], gval["mean_ic>min"])}
    ${row("t-statistic (Newey-West)", dev.ic_tstat_nw, val && val.ic_tstat_nw, x => fmt.n(x, 2), x => fmt.n(x, 2), gdev.ic_tstat_nw, gval.ic_tstat_nw)}
    ${row("Net Sharpe after costs", dev.net_sharpe, val && val.net_sharpe, x => fmt.sg(x, 2), x => fmt.sg(x, 2), gdev["net_sharpe>min"], gval["net_sharpe>min"])}
    ${row("Gross Sharpe", dev.gross_sharpe, val && val.gross_sharpe, x => fmt.sg(x, 2), x => fmt.sg(x, 2))}
    ${row("Turnover per day", dev.mean_daily_turnover, val && val.mean_daily_turnover, x => fmt.n(x, 2), x => fmt.n(x, 2), gdev.mean_daily_turnover)}
    ${row("Quintile monotonicity", dev.bucket_monotonicity, val && val.bucket_monotonicity, x => fmt.sg(x, 1), x => fmt.sg(x, 1))}
    ${row("Years with positive IC", dev.ic_years_positive, val && val.ic_years_positive, x => x + " of " + dev.ic_years_total, x => x + " of " + val.ic_years_total)}
    ${row("Max drawdown (net)", dev.max_drawdown_net, val && val.max_drawdown_net, x => fmt.pct(x, 1), x => fmt.pct(x, 1))}
    </tbody></table></div><div class="sub" style="margin-top:8px">✓ and ✕ show the gate result. Gates: dev t ≥ ${esc((gcfg.dev || {}).min_ic_tstat_nw)}, validation t ≥ ${esc((gcfg.validation || {}).min_ic_tstat_nw)}, net Sharpe > 0.</div>` : "";

  let charts = "";
  if (dev) {
    const gauges = [];
    const t1 = dev.ic_tstat_nw, gt1 = (gcfg.dev || {}).min_ic_tstat_nw || GATE.dev;
    gauges.push(figure({ title: "Development t-statistic against its gate", svg: gauge({ value: t1, gate: gt1, min: Math.min(-2, Math.floor(t1 - 1)), max: Math.max(4, Math.ceil(t1 + 1)), label: "t", aria: "Development t-statistic" }) }));
    if (val) { const t2 = val.ic_tstat_nw, gt2 = (gcfg.validation || {}).min_ic_tstat_nw || GATE.val; gauges.push(figure({ title: "Validation t-statistic against its gate", svg: gauge({ value: t2, gate: gt2, min: Math.min(-2, Math.floor(t2 - 1)), max: Math.max(4, Math.ceil(t2 + 1)), label: "t", aria: "Validation t-statistic" }) })); }
    const years = Array.from(new Set([...Object.keys(dev.ic_by_year || {}), ...Object.keys((val && val.ic_by_year) || {})])).sort();
    const ser = [{ name: "Development", color: C.dev, values: years.map(y => (dev.ic_by_year || {})[y]) }];
    if (val) ser.push({ name: "Validation", color: C.val, values: years.map(y => (val.ic_by_year || {})[y]) });
    const q = ["Q1 (lowest)", "Q2", "Q3", "Q4", "Q5 (highest)"];
    const qs = [{ name: "Development", color: C.dev, values: dev.bucket_mean_returns_bps || [] }]; if (val) qs.push({ name: "Validation", color: C.val, values: val.bucket_mean_returns_bps || [] });
    const bps = [0, 2.5, 5, 10];
    const ls = [{ name: "Development", color: C.dev, values: bps.map(b => (dev.net_sharpe_by_bps || {})[String(b.toFixed ? b.toFixed(1) : b)] ?? (dev.net_sharpe_by_bps || {})[String(b)]) }];
    if (val) ls.push({ name: "Validation", color: C.val, values: bps.map(b => (val.net_sharpe_by_bps || {})[b.toFixed(1)] ?? (val.net_sharpe_by_bps || {})[String(b)]) });
    const legend = [{ label: "Development", color: C.dev }, ...(val ? [{ label: "Validation", color: C.val }] : [])];
    const ci = [{ label: "Development", color: C.dev, point: dev.net_sharpe, lo: (dev.net_sharpe_ci95 || [])[0], hi: (dev.net_sharpe_ci95 || [])[1] }]; if (val) ci.push({ label: "Validation", color: C.val, point: val.net_sharpe, lo: (val.net_sharpe_ci95 || [])[0], hi: (val.net_sharpe_ci95 || [])[1] });
    charts = `<div class="panel"><div class="panel-head"><div><h2>The evidence</h2><p class="sub">Hover any mark for its value.</p></div></div>
      ${gauges.join("<hr class='rule'>")}<hr class="rule">
      ${figure({ title: "Rank IC by year", sub: "Does the score order stocks correctly, year by year?", svg: columns({ cats: years, series: ser, yFmt: x => fmt.n(x, 3), vFmt: x => fmt.n(x, 4), aria: "Rank IC by year" }), legend, table: { head: ["Year", ...ser.map(s => s.name)], rows: years.map((y, i) => [y, ...ser.map(s => s.values[i] == null ? "–" : fmt.n(s.values[i], 4))]) } })}<hr class="rule">
      ${figure({ title: (hz === 1 ? "Average next-day return" : `Average ${hz}-day forward return`) + " by score quintile (bps)", sub: "A real signal climbs from Q1 to Q5.", svg: columns({ cats: q.slice(0, (dev.bucket_mean_returns_bps || []).length || 5), series: qs, yFmt: x => fmt.n(x, 0), vFmt: x => fmt.n(x, 2) + " bps", aria: "Quintile returns" }), legend, table: { head: ["Quintile", ...qs.map(s => s.name)], rows: q.map((n, i) => [n, ...qs.map(s => s.values[i] == null ? "–" : fmt.n(s.values[i], 2))]) } })}<hr class="rule">
      ${figure({ title: "Net Sharpe as trading costs rise", sub: "One-way cost in basis points. The protocol assumes 5.", svg: lineChart({ xs: bps, series: ls, xTitle: "One-way cost (bps)", aria: "Net Sharpe against cost" }), legend, table: { head: ["Cost (bps)", ...ls.map(s => s.name)], rows: bps.map((b, i) => [b, ...ls.map(s => s.values[i] == null ? "–" : fmt.n(s.values[i], 2))]) } })}<hr class="rule">
      ${figure({ title: "Net Sharpe with its 95% bootstrap range", sub: "If the range crosses zero, the data cannot say the edge is positive.", svg: intervals({ rows: ci, pointName: "Net Sharpe", aria: "Net Sharpe interval" }), legend, table: { head: ["Split", "Net Sharpe", "Low", "High"], rows: ci.map(c => [c.label, fmt.n(c.point, 2), fmt.n(c.lo, 2), fmt.n(c.hi, 2)]) } })}</div>`;
  } else {
    charts = `<div class="panel"><h2>The evidence</h2><p class="sub">${L.status === "rejected_thesis" ? "This idea was stopped before any code existed, so there is nothing to backtest." : "This idea never produced valid code, so it was never backtested."}</p>
      <div class="callout">That is the system working as designed: a candidate that cannot be tested honestly is recorded and set aside, not forced through.</div></div>`;
  }

  const why = d.explain.map(x => `<div class="why-item"><span class="ic ${x.tone}">${TONE_ICON[x.tone] || "•"}</span><div><h4>${esc(x.title)}</h4>${x.detail ? `<p>${esc(x.detail)}</p>` : ""}${x.bullets && x.bullets.length ? `<ul>${x.bullets.map(b => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}</div></div>`).join("");
  const field = (k, v) => v && v !== "None" ? `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>` : "";
  const audit = d.audit || [];
  const sibIdx = d.siblings.indexOf(cid), prev = d.siblings[sibIdx - 1], next = d.siblings[sibIdx + 1];
  const O = d.origin || {}, fx = O.thesis_fix, nov = (O.novelty || []).map(n => `${n.proposed}: ${n.result}`).join("; ");
  const cardRows = (O.cards_shown || []).map(c => `<tr><td><b>${esc(c.id)}</b> ${c.cited ? chip("cited", "info") : ""}<span class="sm">${esc(c.theme || "")}</span></td><td>${esc(c.ref || "")}</td>${O.cards_history ? `<td>${c.history.length ? c.history.map(h => `<div class="sm"><a href="${href.cand(h.run, h.id)}">${esc(h.run)} ${esc(h.id)}</a>: ${h.t != null ? "t " + fmt.n(h.t, 2) : esc(String(h.status || "").replace(/_/g, " "))}</div>`).join("") : '<span class="muted">not yet</span>'}</td>` : ""}</tr>`).join("");
  const origin = section({
    title: "Where the idea came from", sub: "What the Hypothesis agent had in front of it, and what happened before any code.", note: noteT("cand", rid + "/" + cid + "#origin", `Origin: ${L.name}`, href.cand(rid, cid)),
    body: `<dl class="kv"><dt>Protocol</dt><dd>${esc((d.protocol || {}).label || "")}</dd><dt>Memory</dt><dd>${O.cross_memory ? `Ideas from ${O.memory_runs} earlier runs${O.rich_feedback ? ", with why each one failed" : ""}` : "This run only, no memory of earlier runs"}</dd>${nov ? `<dt>Novelty check</dt><dd>${esc(nov)}</dd>` : ""}${(O.cards_shown || []).length ? `<dt>Paper cards</dt><dd>${O.cards_shown.length} shown; ${O.cards_cited.length ? "cited " + esc(O.cards_cited.join(", ")) : "none cited"}</dd>` : ""}</dl>
      ${fx ? `<div class="callout ${fx.second_verdict === "approve" ? "good" : "warn"}" style="margin:12px 0 0"><b>Sent back once for a fixable ${esc(fx.kind)} error.</b> The critic first rejected “${esc(fx.original_name)}”: ${esc((fx.first_issues || [])[0] || "")} Its instruction: ${esc(fx.instruction || "")} The revised thesis, “${esc(fx.fixed_name)}”, was ${fx.second_verdict === "approve" ? "approved" : "rejected again"}.</div>` : ""}
      ${cardRows ? `<h3 style="margin-top:14px">Paper cards shown to the Hypothesis agent</h3><div class="scroll-x"><table class="tbl"><thead><tr><th>Card</th><th>Paper</th>${O.cards_history ? "<th>Already tried here</th>" : ""}</tr></thead><tbody>${cardRows}</tbody></table></div>${O.cards_history ? `<p class="sub" style="margin-top:8px">“Already tried here” is what each card had produced in this lab before this run, as the agent saw it.</p>` : ""}` : ""}`,
  });

  const html = `
    <div class="crumbs"><a href="#/runs">Runs</a> / <a href="${href.run(rid)}">${esc(d.run.label)}</a> / ${esc(cid)}</div>
    <div class="panel-head"><div><h1 class="title sm">${esc(L.name)}</h1><div class="chips">${plainChip(cid)}${outcomeChip(L)}${kindChip(d.run.kind)}${protoChip((d.protocol || {}).id)}${L.parent_id ? `<a class="chip plain" href="${href.cand(rid, L.parent_id)}">revision of ${esc(L.parent_id)}</a>` : ""}${L.revised_by ? `<a class="chip plain" href="${href.cand(rid, L.revised_by)}">revised as ${esc(L.revised_by)}</a>` : ""}</div></div>
      <div class="chips">${prev ? `<a class="btn small" href="${href.cand(rid, prev)}">← ${esc(prev)}</a>` : ""}${next ? `<a class="btn small" href="${href.cand(rid, next)}">${esc(next)} →</a>` : ""}${Notes.btn(tgt)}</div></div>
    <div class="verdict ${verdictTone}" style="margin-top:18px"><div class="bar"></div><div><h2>${esc(L.headline)}</h2><p class="sub" style="margin:2px 0 0">${dev ? `Development t = ${fmt.n(dev.ic_tstat_nw, 2)}, net Sharpe ${fmt.sg(dev.net_sharpe, 2)}${val ? `. Validation t = ${fmt.n(val.ic_tstat_nw, 2)}, net Sharpe ${fmt.sg(val.net_sharpe, 2)}.` : "."}` : "No backtest was run."}</p></div></div>
    <div class="grid g-side">
      <div>
        ${section({ title: "Why this result", sub: "Rule-based reading of the gates, plus what the language-model critics said. Each point is derived from the numbers on this page.", note: noteT("cand", rid + "/" + cid + "#why", `Why: ${L.name}`, href.cand(rid, cid)), body: `<div class="why">${why || '<div class="empty">Nothing to explain.</div>'}</div>` })}
        ${origin}
        ${section({
          title: "The thesis", sub: "What the Hypothesis agent claimed before seeing any result.", note: noteT("cand", rid + "/" + cid + "#thesis", `Thesis: ${L.name}`, href.cand(rid, cid)),
          body: `<dl class="thesis" style="margin:0"><dt style="margin-top:0">Idea</dt><dd>${esc(th.thesis)}</dd>${field("Who is on the other side, and why the edge could persist", th.counterparty_and_limits)}${field("Direction", th.direction_statement)}${field("Should be stronger where", th.stronger_where)}${field("Should be weaker or absent where", th.weaker_or_absent_where)}${field("Falsified if", th.falsified_if)}${field("Known effect", th.known_effect)}${field("Expected turnover", th.expected_turnover)}${field("Revision reason", th.revision_reason)}</dl>`,
        })}
        ${section({
          title: "The code", sub: "One short function. Higher score means expected outperformance.", note: noteT("cand", rid + "/" + cid + "#code", `Code: ${L.name}`, href.cand(rid, cid)),
          body: `${d.code ? `<pre class="code">${esc(d.code)}</pre>` : '<div class="empty">No code was written.</div>'}${d.formula ? `<p style="margin:12px 0 0;font-size:0.9rem"><b>Formula in words.</b> ${esc(d.formula)}</p>` : ""}${d.normalization ? `<p style="margin:6px 0 0;font-size:0.9rem" class="ink2"><b>Scaling and missing data.</b> ${esc(d.normalization)}</p>` : ""}
          ${(R.attempts || []).length > 1 || (R.attempts || []).some(a => !a.ok) ? `<details class="fold"><summary>Implementation attempts (${R.attempts.length})</summary><div>${R.attempts.map(a => `<p style="margin:0 0 6px;font-size:0.88rem">Attempt ${a.attempt}: ${a.ok ? chip("valid", "good") : chip(a.failure_class || "failed", "bad")} ${esc(a.error || "")}</p>`).join("")}</div></details>` : ""}`,
        })}
        ${audit.length ? section({
          title: "What the language models saw and said", sub: `${audit.length} calls while this idea was being processed (matched by timestamp). Prompts and raw replies, unedited.`, note: noteT("cand", rid + "/" + cid + "#audit", `Audit trail: ${L.name}`, href.cand(rid, cid)),
          body: audit.map(a => `<details class="llm-row"><summary>${chip((ROLE[a.role] || { label: a.role }).label, "llm")}<span class="muted num">${fmt.int(a.tokens_in)} in · ${fmt.int(a.tokens_out)} out · ${fmt.n(a.latency, 1)} s</span></summary><pre>${esc("PROMPT\n" + a.user)}</pre><pre>${esc("REPLY\n" + a.raw)}</pre></details>`).join(""),
        }) : ""}
      </div>
      <div>${dev ? `<div class="panel"><div class="panel-head"><div><h2>Development against validation</h2><p class="sub">The same gates on data the idea was and was not tuned on.</p></div></div>${cmp}</div>` : ""}${charts}</div>
    </div>`;
  return { html, note: tgt };
};

/* ================================================================== FAILURE LAB */
Pages.failures = async (anchor) => {
  const [f, o] = await Promise.all([api("failures"), api("overview")]);
  const cfg = o.config || {}, gdv = (cfg.gates || {}).dev || {}, gvl = (cfg.gates || {}).validation || {};
  const rev = f.revisions || [], revState = n => { const r = rev.find(x => x.n === n); return r ? r.state : null; };
  const stateChip = s => s === "applied" ? chip("Fixed and kept", "good") : s === "proposed" ? chip("Proposed. Waiting for your decision", "warn") : chip("Open", "bad");
  const jump = [["overreject", "Critic too harsh"], ["knife", "A signal that wasn't"], ["complexity", "Complexity cap"], ["repeats", "Repeated ideas"], ["dupes", "Near-duplicates now"], ["dsr", "Deflated Sharpe"], ["revisions", "Revision log"]];

  // 1 over-rejection
  const oa = f.overreject.a, ob = f.overreject.b, bench = f.overreject.bench || {};
  const nrej = r => r.funnel[0].n - r.funnel[1].n;
  const benchLine = v => { const b = bench[v]; return b ? `${b.sound_approved} of ${b.n_sound} sound theses approved, ${b.unsound_rejected} of ${b.n_unsound} unsound theses rejected` : "–"; };
  const c1 = oa && ob ? section({
    id: "case-overreject", title: "The first critic rejected ideas for vague reasons", chips: stateChip(revState(1)), note: noteT("case", "overreject", "Case: critic over-rejection", "#/failures/overreject"),
    sub: `${esc(oa.label)} used critic prompt v1; ${esc(ob.label)} used the fixed prompt v2. Same model, same budget, new ideas.`,
    body: `<div class="grid g2"><div>
      ${figure({
        title: "Before and after the prompt fix", svg: columns({ cats: ["Stopped by the critic", "Reached a backtest"], series: [{ name: "Critic v1", color: C.muted, values: [nrej(oa), oa.funnel[3].n] }, { name: "Critic v2", color: C.s3, values: [nrej(ob), ob.funnel[3].n] }], yFmt: x => fmt.n(x, 0), vFmt: x => fmt.n(x, 0) + " ideas", h: 220, aria: "Critic v1 against v2" }),
        legend: [{ label: "Critic v1 (" + oa.label + ")", color: C.muted }, { label: "Critic v2 (" + ob.label + ")", color: C.s3 }], table: { head: ["", "Critic v1", "Critic v2"], rows: [["Stopped by the critic", nrej(oa), nrej(ob)], ["Reached a backtest", oa.funnel[3].n, ob.funnel[3].n], ["Tokens per backtested idea", fmt.int(oa.tokens_per_dev), fmt.int(ob.tokens_per_dev)]] },
      })}
      <p class="ink2" style="font-size:0.92rem">Tokens per backtested idea fell from <b>${fmt.k(oa.tokens_per_dev)}</b> to <b>${fmt.k(ob.tokens_per_dev)}</b>. Under v1 the critic starved the backtest, which is the only place an idea can be settled.</p>
    </div><div>
      <h3>What v1 rejected, and why</h3>
      <table class="tbl"><tbody>${f.overreject.rejected.map(r => `<tr><td class="mono">${esc(r.id)}</td><td><a href="${href.cand("real_a", r.id)}">${esc(r.name)}</a><span class="sm">${esc(r.issue)}</span></td><td>${chip(r.label, r.label === "named defect" ? "good" : r.label === "generic worry" ? "warn" : "")}</td></tr>`).join("")}</tbody></table>
      <p class="sub" style="margin-top:8px">Labels are the author's reading in the revision log: two rejections named a real defect, three were generic worries.</p></div></div>
    <hr class="rule"><div class="grid g2"><div><h3>Diagnosis</h3><p class="ink2" style="margin:0;font-size:0.92rem">The v1 prompt itself asked "would costs likely overwhelm it?" and told the critic to be skeptical. That turned "unproven" into "unsound" and pre-empted a question the deterministic backtest answers.</p></div>
    <div><h3>Change</h3><p class="ink2" style="margin:0;font-size:0.92rem">Prompt v2: reject only for a named defect. Cost, familiarity and "unproven" become warnings. Tested on a labelled critic benchmark: v1 → ${esc(benchLine("v1"))}; v2 → ${esc(benchLine("v2"))}.</p></div></div>
    <div class="callout warn" style="margin:14px 0 0"><b>Weak evidence, said plainly.</b> The benchmark has 7 cases written by the author, so it is not independent, and v2 rejected none of the 8 live ideas in ${esc(ob.label)}. Its real-world recall is untested beyond the 4 planted cases.</div>`,
  }) : "";

  // 2 knife edge
  const ke = (f.knife_edge || []).map(k => {
    const df = k.dev_full, vf = k.val_full;
    const years = Array.from(new Set([...Object.keys(df.ic_by_year || {}), ...Object.keys(vf.ic_by_year || {})])).sort();
    const q = ["Q1 (lowest)", "Q2", "Q3", "Q4", "Q5 (highest)"];
    return `<div class="grid g2"><div>
      ${figure({ title: "t-statistic against each gate", svg: `<div style="margin-bottom:22px">${gauge({ value: df.ic_tstat_nw, gate: gdv.min_ic_tstat_nw, min: -1, max: 4, label: "Development t", aria: "Development t" })}</div>` + gauge({ value: vf.ic_tstat_nw, gate: gvl.min_ic_tstat_nw, min: -1, max: 4, label: "Validation t", aria: "Validation t" }), sub: `Passed the development gate by ${fmt.n(df.ic_tstat_nw - gdv.min_ic_tstat_nw, 3)}.` })}
      ${figure({ title: "Quintile returns, development against validation (bps)", svg: columns({ cats: q, series: [{ name: "Development", color: C.dev, values: df.bucket_mean_returns_bps }, { name: "Validation", color: C.val, values: vf.bucket_mean_returns_bps }], yFmt: x => fmt.n(x, 0), vFmt: x => fmt.n(x, 2) + " bps", h: 220, aria: "Quintile returns" }), legend: [{ label: "Development", color: C.dev }, { label: "Validation", color: C.val }], table: { head: ["Quintile", "Development", "Validation"], rows: q.map((n, i) => [n, fmt.n(df.bucket_mean_returns_bps[i], 2), fmt.n(vf.bucket_mean_returns_bps[i], 2)]) } })}
    </div><div>
      <h3>${esc(k.name)} <a class="chip plain" href="${href.cand(k.run, k.id)}">open ${esc(k.key)}</a></h3>
      <div class="why" style="margin-top:10px">${k.explain.filter(x => x.tone !== "info" || /Results critic/.test(x.title) === false).slice(0, 7).map(x => `<div class="why-item"><span class="ic ${x.tone}">${TONE_ICON[x.tone] || "•"}</span><div><h4>${esc(x.title)}</h4>${x.detail ? `<p>${esc(x.detail)}</p>` : ""}${x.bullets && x.bullets.length ? `<ul>${x.bullets.map(b => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}</div></div>`).join("")}</div>
    </div></div>`;
  }).join("<hr class='rule'>");
  const r2 = rev.find(x => x.n === 2);
  const c2 = section({
    id: "case-knife", title: "A signal that looked real in development", chips: stateChip(revState(2)), note: noteT("case", "knife", "Case: dev-pass, validation-fail", "#/failures/knife"),
    sub: "It cleared every development gate, so the system spent one of its six validation looks on it.",
    body: (ke || `<div class="empty">No candidate has passed development and then failed validation yet.</div>`) +
      (r2 ? `<hr class="rule"><div class="grid g2"><div><h3>Diagnosis</h3><p class="ink2" style="margin:0;font-size:0.92rem">${esc(r2.diagnosis)}</p></div><div><h3>Proposed change</h3><p class="ink2" style="margin:0;font-size:0.92rem">${esc(r2.change)}</p></div></div><div class="callout info" style="margin:14px 0 0"><b>Decision for you.</b> Revision #2 is proposed, not applied. It needs your approval, then a placebo re-run and a new batch of ideas, so the change is judged on data it was not designed on.</div>` : ""),
  });

  // 3 complexity
  const cxs = f.complexity || [], cap = gdv.max_complexity_nodes, ctr = f.complexity_tried || {}, nh = ctr.no_hint || {}, wh = ctr.hint || {};
  const rate = x => x && x.tried ? x.failed / x.tried : null;
  const c3 = section({
    id: "case-complexity", title: "The implementer could not get under the complexity cap", chips: stateChip(revState(8)), note: noteT("case", "complexity", "Case: complexity-cap failures", "#/failures/complexity"),
    sub: `${cxs.length} ideas never produced valid code because the formula stayed above ${cap} code nodes, even after the error was shown and the code retried.`,
    body: cxs.length ? `<div class="grid g2"><div>
      ${figure({ title: "Coded ideas that never got under the cap", svg: columns({ cats: ["Before the hint", "With the hint"], series: [{ name: "Share of coded ideas", color: C.s1, values: [rate(nh), rate(wh)].map(x => x == null ? null : x * 100) }], yFmt: x => fmt.n(x, 0) + "%", vFmt: x => fmt.n(x, 1) + "%", h: 200, aria: "Complexity failures before and after the hint" }), table: { head: ["", "Coded ideas", "Never under the cap", "Share"], rows: [["Before the hint", nh.tried, nh.failed, fmt.pct(rate(nh), 1)], ["With the hint", wh.tried, wh.failed, fmt.pct(rate(wh), 1)]] } })}
      <p class="sub">Real-data runs only. Before: ${nh.failed || 0} of ${nh.tried || 0}. With the hint (protocol v0.2 from run v02_3 on, and v0.3): ${wh.failed || 0} of ${wh.tried || 0}. Small numbers.</p>
      <h3 style="margin-top:14px">Diagnosis</h3><p class="ink2" style="margin:0;font-size:0.92rem">The system filed these as <b>coding_bug</b>, but nothing was buggy: the formula was too large. The implementer prompt asked for short code (about 25 lines) but never stated the node cap, so the model guessed at the limit.</p>
      <h3 style="margin-top:14px">Change (revision #8)</h3><p class="ink2" style="margin:0;font-size:0.92rem">In the v0.2 and v0.3 configs the implementer prompt states the real limit, and the repair message says what to cut. The 1-day protocol is unchanged.</p>
    </div><div><table class="tbl"><thead><tr><th>Idea</th><th class="r">Code nodes per attempt</th><th>Hint</th></tr></thead><tbody>${cxs.map(c => `<tr><td><a href="${href.cand(c.run, c.id)}">${esc(c.name)}</a><span class="sm">${esc(c.run_label)}, ${esc(c.id)}</span></td><td class="r num">${c.nodes.map(n => n.nodes).join(" → ")}</td><td>${c.hint ? chip("with hint", "info") : plainChip("before")}</td></tr>`).join("")}</tbody></table></div></div>` : `<div class="empty">No complexity-cap failures in any run.</div>`,
  });

  // 4 repeats
  const reps = f.repeats || [], rsp = f.repeat_split || {};
  const c4 = section({
    id: "case-repeats", title: "The same ideas came back, until runs could see earlier runs", chips: stateChip(revState(3)), note: noteT("case", "repeats", "Case: ideas re-invented across runs", "#/failures/repeats"),
    sub: "Matched by a bit-for-bit identical development result: different wording and different code, same signal.",
    body: `${rsp.memory && rsp.no_memory ? `<div class="facts"><div class="fact"><b>${rsp.no_memory.repeats} of ${rsp.no_memory.backtested}</b><span>backtested ideas were exact repeats, without memory</span></div><div class="fact"><b>${rsp.memory.repeats} of ${rsp.memory.backtested}</b><span>with memory across runs</span></div></div>` : ""}
      ${reps.length ? `<table class="tbl"><thead><tr><th>Shared development IC</th><th>Appeared in</th><th class="r">t-stat</th></tr></thead><tbody>${reps.map(r => `<tr><td class="mono">${esc(r.fingerprint)}<span class="sm">${r.n_runs} runs</span></td><td>${r.items.map(i => `<div><a href="${href.cand(i.run, i.id)}">${esc(i.name)}</a> <span class="muted">· ${esc(i.run_label)} ${esc(i.id)}</span> ${i.memory ? chip("memory on", "info") : ""}</div>`).join("")}</td><td class="r">${fmt.n(r.items[0].t, 2)}</td></tr>`).join("")}</tbody></table>` : `<div class="empty">No repeated results across runs.</div>`}
      <div class="grid g2" style="margin-top:14px"><div><h3>Diagnosis</h3><p class="ink2" style="margin:0;font-size:0.92rem">Every run started with an empty memory, so the Hypothesis agent kept re-proposing the most obvious ideas. Exact matches undercount the problem: by name and mechanism, the <a href="#/docs/GENERATOR_BASELINE">generator baseline</a> found 20% of new ideas repeating an earlier run.</p></div>
      <div><h3>Change (revisions #3 and #4)</h3><p class="ink2" style="margin:0;font-size:0.92rem">Runs can read every earlier idea and how it ended (<span class="mono">--cross-memory</span>), why it failed (<span class="mono">--rich-feedback</span>), and a check for near-repeats (<span class="mono">--novelty-check</span>). Afterwards 0 of 16 new ideas repeated an earlier one (<a href="#/docs/GENERATOR_AFTER_STAGE1">report</a>). Each repeat had cost tokens and one more development trial that the gates do not count.</p></div></div>`,
  });

  // 4b near-duplicates under the 5-day protocols (the current bottleneck)
  const trj = f.thesis_rejections || [], KINDS = ["near-duplicate", "sign or formula", "said infeasible", "mechanism"];
  const runs5 = o.runs.filter(r => r.kind === "real" && r.protocol !== "0.1").sort((a, b) => String(a.created || a.id).localeCompare(String(b.created || b.id)));
  const kc = (rid, k) => trj.filter(x => x.run === rid && (k == null || x.kind === k)).length;
  const fixRuns = runs5.filter(r => (r.features || []).includes("thesis fix")), fixRej = trj.filter(x => fixRuns.some(r => r.id === x.run));
  const latestDup = trj.filter(x => x.kind === "near-duplicate" && fixRuns.some(r => r.id === x.run));
  const c7 = section({
    id: "case-dupes", title: "The critic now rejects new ideas as near-duplicates", chips: chip("Open. Decision waiting on you", "warn"), note: noteT("case", "dupes", "Case: near-duplicate rejections", "#/failures/dupes"),
    sub: `Under the 5-day protocols the thesis critic rejected ${trj.length} ideas, ${trj.filter(x => x.kind === "near-duplicate").length} of them as near-duplicates of something in memory.${fixRuns.length ? ` Since the two critic fixes, ${fixRej.filter(x => x.kind === "near-duplicate").length} of ${fixRej.length} rejections were near-duplicates.` : ""}`,
    body: `<div class="scroll-x"><table class="tbl"><thead><tr><th>Run</th><th class="r">Ideas</th>${KINDS.map(k => `<th class="r">${esc(k)}</th>`).join("")}<th class="r">All rejections</th></tr></thead><tbody>${runs5.map(r => `<tr><td><a href="${href.run(r.id)}">${esc(r.label)}</a><span class="sm">${esc(r.protocol_label)}</span></td><td class="r">${r.new_ideas}</td>${KINDS.map(k => `<td class="r">${kc(r.id, k) || "–"}</td>`).join("")}<td class="r">${kc(r.id)}</td></tr>`).join("")}</tbody></table></div>
      <p class="sub" style="margin-top:8px">Kinds are read from the critic's first stated issue: a simple text match, so treat them as approximate.</p>
      ${latestDup.length ? `<h3 style="margin-top:14px">What the critic said, after the fixes</h3><table class="tbl"><tbody>${latestDup.map(x => `<tr><td style="min-width:200px"><a href="${href.cand(x.run, x.id)}">${esc(x.name)}</a><span class="sm">${esc(x.run_label)}, ${esc(x.id)}</span></td><td class="ink2" style="font-size:0.9rem">${esc(x.issue)}</td></tr>`).join("")}</tbody></table>` : ""}
      <hr class="rule"><div class="grid g2"><div><h3>Keep it strict</h3><p class="ink2" style="margin:0;font-size:0.92rem">Each near-duplicate costs one idea slot, but repeated mechanisms never reach the backtest, so the number of looks at the 2013-2018 data stays small. The gates do not correct for many looks (revision #2 is still open), so this strictness is doing part of that job.</p></div>
      <div><h3>Loosen it</h3><p class="ink2" style="margin:0;font-size:0.92rem">Count exposure to a different market series as a new idea when its economic channel differs. More ideas would reach the backtest, and so would more chances of a lucky pass, so it would need a multiple-testing correction first.</p></div></div>
      <div class="callout info" style="margin:14px 0 0"><b>Decision for you.</b> Nothing has been changed yet.</div>`,
  });

  // 5 dsr
  const d0 = (f.dsr || [])[0];
  const c5 = section({
    id: "case-dsr", title: "Deflated Sharpe is mis-scaled", chips: chip("Known defect. Not a gate yet", "bad"), note: noteT("case", "dsr", "Case: Deflated Sharpe defect", "#/failures/dsr"),
    sub: "It is shown to the results critic but does not decide anything. It is misleading as printed.",
    body: d0 ? `<div class="grid g2"><div><dl class="kv"><dt>Candidate</dt><dd><a href="${href.cand(...d0.key.split("/"))}">${esc(d0.name)}</a></dd><dt>Deflated Sharpe</dt><dd class="num">${d0.dsr.dsr.toExponential(1)}</dd><dt>Benchmark Sharpe (annualised)</dt><dd class="num">${fmt.n(d0.dsr.sr0_daily * Math.sqrt(252), 1)}</dd><dt>Trials</dt><dd>${esc(d0.dsr.n_trials)}</dd><dt>Variance across trial Sharpes</dt><dd class="num">${fmt.n(d0.dsr.trial_sr_var, 4)}</dd></dl></div>
      <div><h3>Diagnosis</h3><p class="ink2" style="margin:0;font-size:0.92rem">The variance across trials is dominated by cost-killed strategies with Sharpe ratios near −6. That makes the expected-maximum benchmark absurdly high (about ${fmt.n(d0.dsr.sr0_daily * Math.sqrt(252), 1)} annualised), so the statistic is close to zero for any candidate.</p><h3 style="margin-top:12px">Fix to try</h3><p class="ink2" style="margin:0;font-size:0.92rem">Estimate trial variance from gross or de-meaned Sharpes, or only from trials with comparable turnover.</p></div></div>` : `<div class="empty">No candidate has a Deflated Sharpe on record.</div>`,
  });

  // 6 revision log
  const c6 = section({
    id: "case-revisions", title: "System revision log", note: noteT("case", "revisions", "Case: revision log", "#/failures/revisions"),
    sub: "Every change to prompts, validators or rules is logged and evaluated on a new batch, never on the batch that motivated it.",
    body: `<div class="scroll-x"><table class="tbl"><thead><tr><th>#</th><th>Status</th><th>What was observed</th><th>Change</th><th>Result</th></tr></thead><tbody>${rev.map(r => `<tr><td class="num">${r.n}</td><td>${stateChip(r.state)}</td><td style="min-width:240px">${inlineMd(esc(r.observed))}</td><td style="min-width:240px">${inlineMd(esc(r.change))}</td><td style="min-width:240px">${inlineMd(esc(r.result))}</td></tr>`).join("")}</tbody></table></div>`,
  });

  return {
    html: `<h1 class="title">Failure lab</h1><p class="lede">Every idea is kept, including the ones that failed. These are the failures that taught the system something: what happened, why, and what changed.</p>
      <div class="chips" style="margin-bottom:18px">${jump.map(j => `<a class="chip plain" href="#/failures/${j[0]}">${esc(j[1])}</a>`).join("")}</div>${c1}${c2}${c3}${c4}${c7}${c5}${c6}`,
    note: noteT("page", "failures", "Page: Failure lab", "#/failures"),
    after() { if (anchor) { const el = document.getElementById("case-" + anchor); if (el) setTimeout(() => el.scrollIntoView({ behavior: "smooth", block: "start" }), 60); } },
  };
};

/* ================================================================== TRUST */
Pages.trust = async () => {
  const t = await api("trust");
  const gate = t.gate_t, cals = t.calibrations && Object.keys(t.calibrations).length ? t.calibrations : { "0.1": Object.assign({ label: "1-day (v0.1)" }, t.calibration) }, ck = Object.keys(cals);
  const cnt = (c, f) => (c.noise ? c.noise[f] || 0 : 0) + (c.expr ? c.expr[f] || 0 : 0);
  const nTot = ck.reduce((a, k) => a + cnt(cals[k], "n"), 0), nPass = ck.reduce((a, k) => a + cnt(cals[k], "n_pass"), 0), nValPass = ck.reduce((a, k) => a + cnt(cals[k], "n_val_pass"), 0);
  const calFig = k => {
    const cal = cals[k], allT = [...(cal.noise ? cal.noise.t : []), ...(cal.expr ? cal.expr.t : [])];
    const lo = Math.floor(Math.min(-3, ...allT)), hi = Math.ceil(Math.max(gate + 1, ...allT));
    return figure({
      title: `t-statistics of 600 signals that contain no information: ${cal.label}`, sub: `300 iid-noise signals and 300 random expressions from the same operator language${k === "0.3" ? ", which can also use the public market features" : ""}, on development data.`,
      svg: histogram({ series: [{ name: "Pure noise signals", color: C.s1, values: cal.noise ? cal.noise.t : [] }, { name: "Random expressions", color: C.s2, values: cal.expr ? cal.expr.t : [] }], lo, hi, bins: (hi - lo) * 4, gate, xTitle: "Newey-West t-statistic", aria: "Histogram of placebo t-statistics, " + cal.label }),
      legend: [{ label: "Pure noise signals", color: C.s1 }, { label: "Random expressions", color: C.s2 }],
      table: { head: ["Group", "Signals", "Passed all gates", "t at or above gate", "Median net Sharpe"], rows: ["noise", "expr"].filter(g => cal[g]).map(g => [g === "noise" ? "Pure noise" : "Random expressions", cal[g].n, cal[g].n_pass, cal[g].n_high_t, fmt.n(cal[g].median_net_sharpe, 1)]) },
    });
  };
  const calNote = k => {
    const c = cals[k], nH = cnt(c, "n_high_t"), nP = cnt(c, "n_pass"), nV = cnt(c, "n_val_pass"), lost = [c.noise, c.expr].every(g => !g || g.high_t_all_lost_money !== false);
    return `${nH} of ${cnt(c, "n")} reached a t-statistic at or above the gate on their own. ` + (nP ? `${nP} also made money after costs and passed every development gate; ${nV} of ${nP} then passed validation.` + (cnt(c, "n_val_unknown") ? ` For ${cnt(c, "n_val_unknown")} of them no validation result was stored, because they passed development only at the current gate; re-run the calibration to settle them.` : "") : nH && lost ? "Every one of them lost money after costs, which is what stops it at the net-Sharpe gate." : "");
  };
  const calTable = `<div class="scroll-x" style="margin-top:14px"><table class="tbl"><thead><tr><th>Protocol</th><th class="r">Pure noise passed dev</th><th class="r">Random expressions passed dev</th><th class="r">Of those, passed validation</th><th class="r">t at or above the gate</th></tr></thead><tbody>${ck.map(k => { const c = cals[k]; return `<tr><td>${esc(c.label)}</td><td class="r">${c.noise ? c.noise.n_pass + " of " + c.noise.n : "–"}</td><td class="r">${c.expr ? c.expr.n_pass + " of " + c.expr.n : "–"}</td><td class="r">${cnt(c, "n_pass") ? cnt(c, "n_val_pass") + " of " + cnt(c, "n_pass") + (cnt(c, "n_val_unknown") ? " (" + cnt(c, "n_val_unknown") + " not checked)" : "") : "–"}</td><td class="r">${cnt(c, "n_high_t")}</td></tr>`; }).join("")}</tbody></table></div>`;
  const calLast = ck[ck.length - 1];
  const nulls = t.null_runs || [], nullN = nulls.reduce((a, r) => a + r.candidates.length, 0), nullP = nulls.reduce((a, r) => a + r.candidates.filter(c => c.dev_passed).length, 0);
  const rows = nulls.map(r => ({ label: r.meta.label, dots: r.candidates.map(c => ({ v: c.dev ? c.dev.t : null, color: c.dev_passed ? C.good : C.muted, tip: `${c.name}\n${c.id} · ${c.status_label}\n${c.dev ? "t = " + fmt.n(c.dev.t, 2) : "never backtested"}` })) }));
  const diag = {}; nulls.forEach(r => r.candidates.forEach(c => { if (c.dev) diag[c.diagnosis] = (diag[c.diagnosis] || 0) + 1; }));
  const fig2 = figure({
    title: "Each language-model idea in a world with nothing to find", sub: `${nullN} ideas from ${nulls.length} runs in which forward returns were shuffled across stocks. One dot per idea.`,
    svg: strip({ rows, lo: -3, hi: 4, gate, aria: "t-statistics of ideas in the null world" }),
    table: { head: ["Run", "Idea", "Outcome", "t"], rows: nulls.flatMap(r => r.candidates.map(c => [r.meta.label, c.id + " " + c.name, c.status_label, c.dev ? fmt.n(c.dev.t, 2) : "–"])) },
  });
  const st = t.selftest || {}, ss = st.summary || {};
  const fig3 = `<table class="tbl"><thead><tr><th>Planted case</th><th>Real look-ahead leak?</th><th>Static check</th><th>Causality replay</th></tr></thead><tbody>${(st.planted || []).map(p => `<tr><td class="mono">${esc(p.case)}</td><td>${p.true_leak ? chip("leak", "bad") : plainChip("not a leak")}</td><td>${p.caught_by_static_vet ? chip("caught", "good") : chip("missed", "bad")}</td><td>${p.caught_when_vet_bypassed ? chip("caught", "good") : chip("missed", "bad")}</td></tr>`).join("")}${(st.controls || []).map(c => `<tr><td class="mono">${esc(c.case)}</td><td>${plainChip("honest control")}</td><td colspan="2">${c.passed_all_checks ? chip("passed every check: no false alarm", "good") : chip("false alarm", "bad")}</td></tr>`).join("")}</tbody></table>`;
  const b1 = t.bench.v1, b2 = t.bench.v2;
  const bn = (b, r) => { const ok = (r.label === "sound" && r.verdict === "approve") || (r.label === "unsound" && r.verdict === "reject"); return chip(r.verdict + (ok ? ", correct" : ", wrong"), ok ? "good" : "bad"); };
  const fig4 = b1 && b2 ? `<table class="tbl"><thead><tr><th>Test thesis</th><th>Truth</th><th>Planted defect</th><th>Critic v1</th><th>Critic v2</th></tr></thead><tbody>${b1.rows.map((r, i) => `<tr><td class="mono">${esc(r.name)}</td><td>${plainChip(r.label)}</td><td>${esc(r.defect || "none")}</td><td>${bn(b1, r)}</td><td>${bn(b2, b2.rows[i])}</td></tr>`).join("")}</tbody></table>
    <div class="callout warn" style="margin:12px 0 0"><b>Limits.</b> Seven cases, written by the author, judged by the same model family that generates the ideas. It shows the critic can tell a named defect from vague worry, not that it is good in general.</div>` : "";

  return {
    html: `<h1 class="title">Can the system be fooled?</h1><p class="lede">A research loop that finds things is only worth something if it does not find things that are not there. Four tests, each one a chance for the system to embarrass itself.</p>
    ${section({ title: "1. Does noise get through the gates?", chips: chip(`${nPass} of ${nTot} passed development, ${nValPass} passed validation`, nValPass ? "bad" : nPass ? "warn" : "good"), sub: "Run once per protocol, before any real idea was scored under it. The gates were frozen after these checks.", note: noteT("fig", "trust-placebo", "Trust: placebo calibration", "#/trust"), body: `<div class="seg" id="cal-seg" style="margin-bottom:12px">${ck.map(k => `<button data-p="${esc(k)}" aria-pressed="${k === calLast}">${esc(cals[k].label)}</button>`).join("")}</div><div id="cal-fig">${calFig(calLast)}</div><p class="ink2" id="cal-note" style="font-size:0.92rem;margin:12px 0 0">${esc(calNote(calLast))}</p>${calTable}<p class="ink2" style="font-size:0.92rem;margin:12px 0 0">A zero count never proves a zero rate: with 600 trials the 95% upper bound on the pass rate is about 0.5%.</p>` })}
    ${section({ title: "2. Does the full loop invent stories for noise?", chips: nullP === 0 ? chip(`0 of ${nullN} passed`, "good") : chip(`${nullP} of ${nullN} passed`, "bad"), note: noteT("fig", "trust-null", "Trust: null-world language-model runs", "#/trust"), body: `${fig2}<p class="ink2" style="font-size:0.92rem;margin:12px 0 0">Results critic diagnoses on the backtested ideas: ${Object.entries(diag).map(([k, v]) => `${v} × ${String(k).replace(/_/g, " ")}`).join(", ") || "none"}.</p><div class="callout" style="margin:12px 0 0"><b>Power.</b> With about 0.6% chance of a false pass per idea, ${nullN} ideas can only detect a large problem. They cannot show that small ones are absent.</div>` })}
    ${section({ title: "3. Are planted look-ahead bugs caught?", chips: ss.missed_by_all_layers && ss.missed_by_all_layers.length === 0 ? chip(`${ss.planted_leaks} of ${ss.planted_leaks} leaks caught, ${(ss.false_alarms || []).length} false alarms`, "good") : chip("a leak was missed", "bad"), sub: "Six deliberate look-ahead bugs, three non-leak violations, and three honest controls. The replay test runs even when the static check is bypassed.", note: noteT("fig", "trust-selftest", "Trust: planted-leak self test", "#/trust"), body: fig3 })}
    ${section({ title: "4. Can the thesis critic tell sound from unsound?", chips: b2 ? chip(`v2: ${b2.sound_approved}/${b2.n_sound} sound approved, ${b2.unsound_rejected}/${b2.n_unsound} unsound rejected`, "info") : "", sub: "The benchmark that justified fixing the critic prompt (see Failure lab).", note: noteT("fig", "trust-bench", "Trust: critic benchmark", "#/trust"), body: fig4 })}`,
    note: noteT("page", "trust", "Page: Trust tests", "#/trust"),
    after(el) {
      const seg = $("#cal-seg", el); if (!seg) return;
      seg.onclick = e => { const b = e.target.closest("button"); if (!b) return; const k = b.dataset.p; $("#cal-fig", el).innerHTML = calFig(k); $("#cal-note", el).textContent = calNote(k); $$("#cal-seg button", el).forEach(x => x.setAttribute("aria-pressed", String(x.dataset.p === k))); };
    },
  };
};

/* ================================================================== COMPARE */
Pages.compare = async () => {
  const d = await api("compare");
  const runs = d.runs.filter(r => r.kind !== "mock");
  const real = runs.filter(r => r.kind === "real" || r.kind === "ablation"), nul = runs.filter(r => r.kind === "placebo");
  const mk = list => `<div class="scroll-x"><table class="tbl"><thead><tr><th>Run</th><th>Setup</th><th class="r">Ideas</th><th class="r">Backtested</th><th class="r">Stopped by critic</th><th class="r">Code never valid</th><th class="r">Valid code, first try</th><th class="r">Passed dev</th><th class="r">Passed validation</th><th class="r">Tokens</th><th class="r">Tokens per backtested idea</th></tr></thead><tbody>
    ${list.map(r => `<tr class="click" data-go="${href.run(r.id)}"><td class="name" style="white-space:nowrap"><a href="${href.run(r.id)}">${esc(r.label)}</a></td><td style="white-space:nowrap">${esc(r.workflow === "single_agent" ? "single agent" : r.workflow === "multi_agent_no_critic" ? "no critics" : "multi-agent")}${r.critic_prompt && r.critic_prompt !== "off" ? ", critic " + esc(r.critic_prompt) : ""}<span class="sm">${esc(r.protocol_label || "")}</span></td>
      <td class="r">${r.new_ideas}${r.n_candidates > r.new_ideas ? `<span class="sm">+${r.n_candidates - r.new_ideas} revision</span>` : ""}</td><td class="r">${r.reached_dev}</td><td class="r">${r.thesis_rejected}</td><td class="r">${r.invalid_code}</td><td class="r">${r.first_try_valid == null ? "–" : fmt.pct(r.first_try_valid)}<span class="sm">${r.ever_valid == null ? "" : fmt.pct(r.ever_valid) + " after repair"}</span></td><td class="r">${r.dev_pass}</td><td class="r">${r.val_pass}</td><td class="r">${fmt.k(r.tokens)}</td><td class="r">${fmt.k(r.tokens_per_dev)}</td></tr>`).join("")}</tbody></table></div>`;
  const multi = real.find(r => r.id === "abl_multi"), single = real.find(r => r.id === "abl_single");
  const ratio = multi && single && multi.tokens_per_dev && single.tokens_per_dev ? multi.tokens_per_dev / single.tokens_per_dev : null;
  const roleKeys = ["hypothesis", "critic_thesis", "implement", "critic_results", "single"];
  const roleLegend = roleKeys.filter(k => runs.some(r => r.by_role && r.by_role[k])).map(k => ({ label: ROLE[k].label, color: ROLE[k].color }));
  const bars = list => hbars({ rows: list.map(r => ({ label: r.label, value: r.tokens_per_dev, show: fmt.k(r.tokens_per_dev), color: C.s1 })), aria: "Tokens per backtested idea" });
  const stacks = real.map(r => `<div style="display:grid;grid-template-columns:170px 1fr;gap:12px;align-items:center;margin:8px 0"><span class="lbl" style="font-size:0.86rem">${esc(r.label)}</span>${stackBar(Object.entries(r.by_role || {}).map(([k, v]) => ({ value: v.tokens_in + v.tokens_out, label: (ROLE[k] || { label: k }).label, color: (ROLE[k] || { color: C.muted }).color, show: fmt.int(v.tokens_in + v.tokens_out) + " tokens" })), { w: 520, h: 18, aria: "Tokens by role for " + r.label })}</div>`).join("");
  const html = `<h1 class="title">Does each part of the system earn its tokens?</h1><p class="lede">Same model, same gates, same budget. Change one thing, compare. Treat every difference as an anecdote.</p>
    <div class="callout warn"><b>Small samples.</b> Eight ideas per run and a single replicate per arm. Language-model sampling noise was not measured, so none of these differences is statistically established. Later runs also changed the protocol, so compare runs within the same protocol.</div>
    ${section({ title: "Real runs and ablations", sub: "Click a row to open the run.", note: noteT("group", "compare-table", "Compare: table", "#/compare"), body: mk(real) })}
    <div class="grid g2">
      ${section({ title: "Cost of an idea that reaches a backtest", sub: "Total tokens divided by ideas that were actually tested.", note: noteT("fig", "compare-cost", "Compare: tokens per tested idea", "#/compare"), body: figure({ title: "", svg: bars(real), table: { head: ["Run", "Tokens per backtested idea"], rows: real.map(r => [r.label, fmt.int(r.tokens_per_dev)]) } }) + (ratio ? `<p class="ink2" style="font-size:0.92rem;margin:10px 0 0">The multi-agent arm spent <b>${fmt.n(ratio, 1)}×</b> as many tokens per tested idea as the single agent, and produced no better candidate.</p>` : "") })}
      ${section({ title: "Where the tokens went", sub: "By agent role. Violet is the single-agent arm's one call.", note: noteT("fig", "compare-roles", "Compare: tokens by role", "#/compare"), body: `${stacks}<div class="legend">${roleLegend.map(l => `<span><i style="background:${l.color}"></i>${esc(l.label)}</span>`).join("")}</div>` })}
    </div>
    ${section({ title: "What this does and does not show", note: noteT("page", "compare-reading", "Compare: reading", "#/compare"), body: `<ul class="ink2" style="margin:0;padding-left:18px;font-size:0.94rem"><li>No arm produced a candidate that qualified. The one development pass came from the arm with the critics switched off, and it failed validation.</li><li>Extra roles did not buy better signals in 8 ideas.${multi && single ? ` Valid code on the first try: multi-agent ${fmt.pct(multi.first_try_valid)}, single agent ${fmt.pct(single.first_try_valid)}. After repairs: ${fmt.pct(multi.ever_valid)} against ${fmt.pct(single.ever_valid)}. The extra implementer role is not obviously earning its tokens.` : ""}</li><li>The critics' value cannot be judged from live runs, where they rejected few ideas. It shows up in the isolated critic benchmark instead (see Trust tests).</li><li>The evaluation notes report that every arm re-invented the same families (overnight drift, low volatility, reversal, momentum, illiquidity). The Failure lab lists the identical results that were matched.</li></ul>` })}
    ${nul.length ? section({ title: "Null-world runs", sub: "For reference only. These had nothing real to find.", note: noteT("group", "compare-null", "Compare: null world", "#/compare"), body: mk(nul) }) : ""}`;
  return { html, note: noteT("page", "compare", "Page: Compare", "#/compare"), after(el) { el.addEventListener("click", e => { if (e.target.closest("a")) return; const tr = e.target.closest("tr[data-go]"); if (tr) location.hash = tr.dataset.go; }); } };
};

/* ================================================================== HOLDOUT */
Pages.holdout = async () => {
  const h = await api("holdout");
  const clean = !h.result_files.length && !h.ledger_loaded_in.length && h.runs_checked.every(r => !r.holdout_touched);
  const lock = `<svg viewBox="0 0 64 64" aria-hidden="true"><rect x="12" y="28" width="40" height="30" rx="4" fill="none" stroke="var(--ink2)" stroke-width="3"/><path d="M20 28 v-8 a12 12 0 0 1 24 0 v8" fill="none" stroke="var(--ink2)" stroke-width="3"/><circle cx="32" cy="42" r="4" fill="var(--ink2)"/></svg>`;
  return {
    html: `<h1 class="title">Holdout</h1><p class="lede">The last line of defence against fooling ourselves. The research loop is never allowed to see it.</p>
    <div class="panel"><div class="lock">${lock}<h2 style="margin-top:12px">${clean ? "Sealed. No result has ever been computed." : "Check this: the holdout may have been touched."}</h2><p class="sub" style="max-width:62ch">${esc(h.window[0])} onward. Checked just now against ${h.runs_checked.length} runs, their ledgers, and the results folder.</p>
      <div class="chips" style="justify-content:center">${clean ? chip("No holdout result files on disk", "good") : chip(h.result_files.length + " holdout files found", "bad")}${h.ledger_loaded_in.length ? chip("Loaded in: " + h.ledger_loaded_in.join(", "), "bad") : chip("No run ledger reports loading it", "good")}${h.runs_checked.every(r => !r.holdout_touched) ? chip("Every run summary says untouched", "good") : chip("A run summary says touched", "bad")}</div></div>
      <div class="note-line" style="text-align:right">${Notes.btn(noteT("page", "holdout", "Holdout", "#/holdout"))}</div></div>
    <div class="grid g2">
      ${section({ title: "The rules", body: `<ol class="ink2" style="margin:0;padding-left:20px;font-size:0.94rem"><li>Validation ends ${esc(h.val_end)}. A ${esc(h.purge_days)}-day purge separates each split.</li><li>The research loop never loads data after that date. This is checked in code and by a test.</li><li>The holdout opens once per protocol version, for a candidate that already passed validation.</li><li>Opening it needs a command-line confirmation phrase. This viewer deliberately has no button for it.</li><li>The number it returns is a final check, not a tuning signal. A bad result is reported, not retried.</li></ol>` })}
      ${section({ title: "What was checked", body: `<table class="tbl"><thead><tr><th>Run</th><th>Summary says</th></tr></thead><tbody>${h.runs_checked.map(r => `<tr><td>${esc(r.label)} <span class="muted mono">${esc(r.id)}</span></td><td>${r.holdout_touched ? chip("touched", "bad") : chip("untouched", "good")}</td></tr>`).join("")}</tbody></table>` })}
    </div>
    ${section({ title: "Why it matters for the comparison above", body: `<p class="ink2" style="margin:0;font-size:0.94rem;max-width:80ch">Every number on the other pages comes from development or validation data, and validation was looked at at most six times per run. Only a candidate that survives both earns the single holdout test. None has yet, which is the honest outcome for a first prototype on free data.</p>` })}`,
    note: noteT("page", "holdout", "Page: Holdout", "#/holdout"),
  };
};

/* ================================================================== NOTES */
Pages.notes = async () => {
  await Notes.load();
  const items = Notes.items.slice().sort((a, b) => b.ts - a.ts);
  const counts = {}; items.forEach(c => { counts[c.tag] = (counts[c.tag] || 0) + 1; });
  const groups = {}; items.forEach(c => { const k = c.target.key + "|" + c.target.type; (groups[k] = groups[k] || { target: c.target, list: [] }).list.push(c); });
  const html = `<h1 class="title">Reviewer notes</h1><p class="lede">Notes pinned to what was on screen. Use them to say why a result is good, why it is bad, or what you would ask next.</p>
    <div class="panel-head" style="margin-bottom:14px"><div class="chips">${Object.entries(TAGS).map(([k, v]) => `<span class="chip ${v.tone}">${esc(v.label)} ${counts[k] || 0}</span>`).join("")}</div>
      <div class="chips"><a class="btn" href="/api/comments/export" download>Export as Markdown</a></div></div>
    ${items.length ? Object.values(groups).map(g => `<section class="panel"><div class="panel-head"><h2 style="font-size:1.15rem">${g.target.href ? `<a href="${esc(g.target.href)}">${esc(g.target.label || g.target.key)}</a>` : esc(g.target.label || g.target.key)}</h2>${Notes.btn(g.target)}</div>${g.list.map(c => Notes.noteHtml({ ...c })).join("")}</section>`).join("") : `<div class="panel"><div class="empty">No notes yet.<br>Press <b>N</b> on any screen, or use the Add a note button, to write the first one.</div></div>`}`;
  return {
    html, note: noteT("page", "notes", "Page: Notes", "#/notes"),
    after(el) {
      el.addEventListener("click", async e => {
        const act = e.target.closest("[data-act]"); if (!act) return;
        const id = act.closest(".note").dataset.id;
        try {
          if (act.dataset.act === "resolve") await apiWrite("POST", "comments/" + id + "/resolve");
          else { if (act.dataset.confirm !== "1") { act.dataset.confirm = "1"; act.textContent = "Really delete?"; return; } await apiWrite("DELETE", "comments/" + id); }
          App.render();
        } catch (err) { /* ignore */ }
      });
    },
  };
};

/* ================================================================== DOCS */
Pages.docs = async (name) => {
  const list = await api("docs");
  const cur = name || (list[0] && list[0].key);
  const doc = cur ? await api("doc?name=" + encodeURIComponent(cur)).catch(() => null) : null;
  return {
    html: `<h1 class="title">Docs</h1><p class="lede">The written record that sits next to the code, shown as written.</p>
      <div class="grid" style="grid-template-columns:230px minmax(0,1fr)"><nav class="docs-nav panel" style="padding:10px">${doc && doc.journal_url ? `<a href="${esc(doc.journal_url)}" target="_blank" rel="noopener">Project journal (opens the shared doc)</a>` : ""}${list.map((d, i) => `${d.group && (i === 0 || list[i - 1].group !== d.group) ? `<div class="grp">${esc(d.group)}</div>` : ""}<a href="#/docs/${d.key}" class="${d.key === cur ? "on" : ""}">${esc(d.title)}</a>`).join("")}</nav>
      <section class="panel md"><div class="panel-head"><div></div>${doc ? Notes.btn(noteT("doc", doc.key, "Doc: " + doc.title, "#/docs/" + doc.key)) : ""}</div>${doc ? md(doc.text) : '<div class="empty">Document not found.</div>'}</section></div>`,
    note: doc ? noteT("doc", doc.key, "Doc: " + doc.title, "#/docs/" + doc.key) : null,
  };
};

/* ================================================================== IDEAS WORKBENCH */
const Ideas = { all: [], runs: [], protoOf: {}, f: { run: "all", proto: "all", out: new Set(), q: "", sort: "run" }, sel: null };

function pipelineSteps(d, live) {
  const R = d.record, L = d.light, th = R.thesis || {}, dev = (R.dev || {}).metrics, val = (R.validation || {}).metrics;
  const gc = d.gates_cfg || {}, tr = R.thesis_review, at = R.attempts || [], okAt = at.findIndex(a => a.ok);
  const S = [];
  const O = d.origin || {}, cardTxt = (O.cards_shown || []).filter(c => c.cited).map(c => c.id + " (" + (c.theme || "") + ")").join(", ");
  S.push({ agent: "s1", name: "Hypothesis agent", state: "pass", head: "Proposed a thesis", det: [cardTxt ? "Started from paper card " + cardTxt + "." : "", th.known_effect ? "Builds on: " + th.known_effect : "Wrote the idea, its mechanism and what would falsify it."].filter(Boolean).join(" ") });
  if (O.thesis_fix) { const x = O.thesis_fix; S.push({ agent: "s2", name: "Thesis critic, first look", state: "warn", head: "Rejected for a fixable " + x.kind + " error and sent back once", det: (x.first_issues || [])[0] || "", more: [["Instruction", x.instruction], ["First version", x.original_name]].filter(y => y[1]) }); }
  if (d.run.critic_prompt === "off") S.push({ agent: "s2", name: "Thesis critic", state: "skip", head: "Switched off in this run", det: "This arm skips the critics on purpose, so the idea goes straight to coding." });
  else if (tr) {
    const v = tr.verdict;
    S.push({ agent: "s2", name: "Thesis critic", state: v === "approve" ? "pass" : "fail", head: v === "approve" ? "Approved" : v === "revise" ? "Sent back for revision" : "Rejected", det: tr.mechanism_assessment || "", more: [["Novelty", tr.novelty_assessment], ["Feasibility", tr.feasibility_assessment], ["Costs", tr.cost_assessment]].filter(x => x[1]), issues: tr.issues });
  } else S.push({ agent: "s2", name: "Thesis critic", state: "skip", head: "No review recorded", det: "" });
  if (L.status === "rejected_thesis") { [["s3", "Implementer"], ["s3", "Safety checks"], ["s3", "Backtest and gates"], ["s4", "Results critic"], ["s3", "Validation"]].forEach(([a, n]) => S.push({ agent: a, name: n, state: "na", head: "Not reached", det: "" })); return S; }
  if (at.length) {
    const bad = at.filter(a => !a.ok);
    S.push({ agent: "s3", name: "Implementer", state: okAt >= 0 ? "pass" : "fail", head: okAt >= 0 ? (at.length === 1 ? "Valid code on the first try" : "Valid code after " + bad.length + " repair" + (bad.length > 1 ? "s" : "")) : "No valid code after " + at.length + " attempts", det: bad.length ? bad.map(a => "Attempt " + a.attempt + ": " + (a.failure_class || "failed") + (a.error ? " (" + String(a.error).slice(0, 110) + ")" : "")).join(". ") : (d.formula || "") });
  } else S.push({ agent: "s3", name: "Implementer", state: "na", head: "Not reached", det: "" });
  const vet = R.vet, va = R.validator;
  if (vet || va) {
    const cr = va && va.causality_replay;
    S.push({ agent: "s3", name: "Safety checks", state: cr && !cr.passed ? "fail" : "pass", head: cr ? (cr.passed ? "Causality replay passed" : "Causality replay FAILED (peeks at the future)") : "Static check passed", det: [vet ? vet.n_nodes + " code nodes (cap " + ((gc.dev || {}).max_complexity_nodes || (gc.dev || {}).complexity_nodes || 150) + ")" : "", va ? "coverage " + fmt.pct(va.coverage, 1) : "", cr ? "replayed at " + (cr.cuts || []).length + " cut dates, " + (cr.mismatches || []).length + " mismatches" : ""].filter(Boolean).join(" · ") });
  } else S.push({ agent: "s3", name: "Safety checks", state: "na", head: "Not reached", det: "Code never passed the static check, sandbox or complexity cap." });
  if (dev) {
    const g = R.gates_dev || {}, failed = g.failed || [];
    S.push({ agent: "s3", name: "Backtest and gates", state: g.passed ? "pass" : "fail", head: g.passed ? "Passed every development gate" : "Failed " + failed.length + " gate" + (failed.length === 1 ? "" : "s"), det: "t " + fmt.n(dev.ic_tstat_nw, 2) + " · net Sharpe " + fmt.sg(dev.net_sharpe, 2) + " · turnover " + fmt.n(dev.mean_daily_turnover, 2) + "/day" + (failed.length ? ". Failed: " + failed.join(", ") : "") });
  } else S.push({ agent: "s3", name: "Backtest and gates", state: "na", head: "Not reached", det: "" });
  const cr2 = R.critic_results;
  if (cr2) S.push({ agent: "s4", name: "Results critic", state: cr2.recommendation === "reject" ? "fail" : cr2.recommendation === "revise" ? "warn" : "pass", head: "Recommended: " + (cr2.recommendation || "?") + (cr2.diagnosis ? " (" + String(cr2.diagnosis).replace(/_/g, " ") + ")" : ""), det: cr2.assessment || "", more: [["Lesson", cr2.lesson], ["Revision hint", cr2.revision_suggestion]].filter(x => x[1]) });
  else S.push({ agent: "s4", name: "Results critic", state: dev ? "skip" : "na", head: dev ? "No review recorded" : "Not reached", det: dev && d.run.critic_prompt === "off" ? "Critics were off in this run." : "" });
  if (val) {
    const gv = ((R.validation || {}).gates || {});
    S.push({ agent: "s3", name: "Validation 2019-2021", state: L.val_passed ? "pass" : "fail", head: L.val_passed ? "Passed validation" : "Failed validation", det: "t " + fmt.n(val.ic_tstat_nw, 2) + " (gate " + ((gc.validation || {}).min_ic_tstat_nw || GATE.val) + ") · net Sharpe " + fmt.sg(val.net_sharpe, 2) + (dev ? " · dev t was " + fmt.n(dev.ic_tstat_nw, 2) : "") });
  } else S.push({ agent: "s3", name: "Validation 2019-2021", state: "na", head: "Not run", det: dev && !(R.gates_dev || {}).passed ? "Only candidates that pass development reach validation." : "" });
  return S;
}
function liveMark(steps, running) {
  if (!running) return steps;
  let seen = false;
  return steps.map(s => {
    if (s.state === "na" && !seen) { seen = true; return Object.assign({}, s, { state: "run", head: "Working on this now…", det: "" }); }
    if (s.state === "na") return Object.assign({}, s, { state: "wait", head: "Waiting", det: "" });
    return s;
  });
}
const stepIcon = { pass: "✓", fail: "✕", warn: "!", skip: "–", na: "·", run: "◔", wait: "·" };
function pipelineHtml(steps) {
  return `<ol class="pipe">${steps.map(s => `<li class="st ${s.state}"><span class="dot">${stepIcon[s.state]}</span><div><div class="sh"><b>${esc(s.name)}</b><span class="sa" style="color:${(ROLE[s.agent] || {}).color || "var(--muted)"}">${s.agent ? esc((ROLE[s.agent] || {}).label || "") : ""}</span></div><div class="sv">${esc(s.head)}</div>${s.det ? `<div class="sd">${esc(s.det)}</div>` : ""}${(s.issues && s.issues.length) || (s.more && s.more.length) ? `<details class="fold"><summary>More</summary><div>${(s.more || []).map(m => `<p><b>${esc(m[0])}.</b> ${esc(m[1])}</p>`).join("")}${(s.issues || []).length ? `<p><b>Issues raised.</b></p><ul>${s.issues.map(i => `<li>${esc(typeof i === "string" ? i : JSON.stringify(i))}</li>`).join("")}</ul>` : ""}</div></details>` : ""}</div></li>`).join("")}</ol>`;
}
function stageDots(c) {
  const lab = ["Proposed", "Thesis review", "Valid code", "Backtested", "Passed dev gates", "Passed validation"];
  return `<span class="dots" data-tip="Reached: ${esc(lab[c.stage])}">${lab.map((l, i) => `<i class="${i <= c.stage ? "on" : ""}${i === c.stage ? " cur" : ""}" style="${i <= c.stage ? "background:" + ((OUTCOMES.find(o => o.key === outcomeKey(c)) || {}).color || "var(--ink)") : ""}"></i>`).join("")}</span>`;
}
function ideasFiltered() {
  const f = Ideas.f, q = f.q.trim().toLowerCase();
  let r = Ideas.all.filter(c => (f.run === "all" || c.run === f.run) && (f.proto === "all" || Ideas.protoOf[c.run] === f.proto) && (!f.out.size || f.out.has(outcomeKey(c))) && (!q || (c.name + " " + c.id + " " + c.headline + " " + (c.known_effect || "")).toLowerCase().includes(q)));
  const by = { dev_t: c => -((c.dev && c.dev.t) ?? -99), net: c => -((c.dev && c.dev.net_sharpe) ?? -99), val_t: c => -((c.val && c.val.t) ?? -99), tokens: c => -(c.tokens || 0), stage: c => -c.stage };
  if (by[f.sort]) r = r.slice().sort((a, b) => by[f.sort](a) - by[f.sort](b));
  return r;
}
function ideasStats(rows) {
  const n = rows.length, bt = rows.filter(c => c.dev).length, dp = rows.filter(c => c.dev_passed).length, vp = rows.filter(c => c.val_passed).length, tok = rows.reduce((s, c) => s + (c.tokens || 0), 0);
  const ts = rows.map(c => c.dev && c.dev.t).filter(x => x != null).sort((a, b) => a - b), med = ts.length ? ts[Math.floor(ts.length / 2)] : null;
  return `<div class="facts"><div class="fact"><b>${n}</b><span>ideas shown</span></div><div class="fact"><b>${bt}</b><span>backtested</span></div><div class="fact"><b>${dp}</b><span>passed dev gates</span></div><div class="fact"><b>${vp}</b><span>passed validation</span></div><div class="fact"><b>${med == null ? "–" : fmt.n(med, 2)}</b><span>median dev t (gate ${GATE.dev})</span></div><div class="fact"><b>${fmt.k(tok)}</b><span>tokens spent</span></div></div>`;
}
function ideasTable() {
  const rows = ideasFiltered();
  $("#idea-stats").innerHTML = ideasStats(rows);
  $("#idea-rows").innerHTML = rows.length ? rows.map(c => `<tr class="click ${Ideas.sel === c.key ? "sel" : ""}" data-key="${esc(c.key)}"><td class="name"><span class="mono idn">${esc(c.id)}</span> ${esc(c.name)}<span class="sm" style="font-weight:400">${esc(runName({ runs: Ideas.runs }, c.run))}${c.parent_id ? " · revision of " + esc(c.parent_id) : ""}</span></td><td>${stageDots(c)}</td><td>${outcomeChip(c)}</td><td class="r">${tstat(c.dev && c.dev.t, GATE.dev)}</td><td class="r">${c.dev ? fmt.sg(c.dev.net_sharpe, 2) : "–"}</td><td class="r">${tstat(c.val && c.val.t, GATE.val)}</td><td class="r">${fmt.k(c.tokens)}</td></tr>`).join("") : `<tr><td colspan="7"><div class="empty">No ideas match these filters.</div></td></tr>`;
}
async function ideaDetail(key) {
  Ideas.sel = key; $$("#idea-rows tr").forEach(tr => tr.classList.toggle("sel", tr.dataset.key === key));
  const box = $("#idea-detail"); if (!key) return;
  const [rid, cid] = key.split("/");
  box.innerHTML = `<div class="loading">Loading…</div>`;
  try {
    const d = await api(`candidate?run=${encodeURIComponent(rid)}&id=${encodeURIComponent(cid)}`);
    if (Ideas.sel !== key) return;
    const L = d.light, R = d.record, th = R.thesis || {}, dev = (R.dev || {}).metrics, val = (R.validation || {}).metrics;
    const tgt = noteT("cand", key, `Idea: ${L.name} (${rid} ${cid})`, href.cand(rid, cid));
    const stat = (k, v) => `<div class="mini"><b>${v}</b><span>${k}</span></div>`;
    const why = d.explain.slice(0, 4).map(x => `<div class="why-item"><span class="ic ${x.tone}">${TONE_ICON[x.tone] || "•"}</span><div><h4>${esc(x.title)}</h4>${x.detail ? `<p>${esc(x.detail)}</p>` : ""}</div></div>`).join("");
    box.innerHTML = `<div class="panel-head"><div><div class="chips">${plainChip(cid)}${outcomeChip(L)}</div><h2 style="margin-top:8px">${esc(L.name)}</h2></div>${Notes.btn(tgt)}</div>
      <div class="verdict ${L.tone === "neutral" ? "" : L.tone}"><div class="bar"></div><div><h3 style="margin:0;font-size:1rem">${esc(L.headline)}</h3></div></div>
      ${th.thesis ? `<p class="idea-thesis">${esc(th.thesis)}</p>` : ""}
      ${dev ? `<div class="minis">${stat("dev t", fmt.n(dev.ic_tstat_nw, 2))}${stat("rank IC", fmt.n(dev.ic_mean, 4))}${stat("net Sharpe", fmt.sg(dev.net_sharpe, 2))}${stat("turnover/day", fmt.n(dev.mean_daily_turnover, 2))}${stat("val t", val ? fmt.n(val.ic_tstat_nw, 2) : "not run")}${stat("val net Sharpe", val ? fmt.sg(val.net_sharpe, 2) : "not run")}</div>` : ""}
      <h3 class="sec">What the system did with it</h3>${pipelineHtml(pipelineSteps(d))}
      ${why ? `<h3 class="sec">Why this result</h3><div class="why">${why}</div>` : ""}
      <div class="chips" style="margin-top:14px"><a class="btn primary" href="${href.cand(rid, cid)}">Open full evidence, code and charts</a><a class="btn" href="${href.run(rid)}">Whole run</a></div>`;
    Notes.refreshBadges(); App.noteTarget = tgt;
  } catch (e) { box.innerHTML = `<div class="err">Could not load this idea.</div>`; }
}
Pages.ideas = async (key1, key2) => {
  const o = await api("overview"); Ideas.runs = o.runs; o.runs.forEach(r => { Ideas.protoOf[r.id] = r.protocol; });
  const lists = await Promise.all(o.runs.filter(r => r.kind !== "mock").map(r => api("run?id=" + encodeURIComponent(r.id)).then(d => d.candidates)));
  Ideas.all = [].concat(...lists);
  const f = Ideas.f;
  const html = `<div class="head-row"><div><h1 class="title sm">Ideas</h1><p class="lede" style="margin:0">Every idea the agents have proposed, what happened to it, and the numbers. Click a row to follow it through the pipeline.</p></div></div>
    <div id="idea-stats"></div>
    <div class="toolbar">
      <label>Run <select id="f-run"><option value="all">All runs</option>${o.runs.filter(r => r.kind !== "mock").map(r => `<option value="${esc(r.id)}" ${f.run === r.id ? "selected" : ""}>${esc(r.label)}</option>`).join("")}</select></label>
      <label>Protocol <select id="f-proto"><option value="all">All protocols</option>${Object.entries(PROTO_NAME).map(([k, l]) => `<option value="${k}" ${f.proto === k ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
      <label>Sort <select id="f-sort">${[["run", "Run order"], ["dev_t", "Dev t, highest first"], ["net", "Net Sharpe, highest first"], ["val_t", "Validation t"], ["stage", "Furthest in pipeline"], ["tokens", "Tokens spent"]].map(([k, l]) => `<option value="${k}" ${f.sort === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <input type="search" id="f-q" placeholder="Search ideas…" value="${esc(f.q)}" aria-label="Search ideas">
    </div>
    <div class="chips filt" id="f-out">${OUTCOMES.map(x => `<button class="fchip" data-o="${x.key}" aria-pressed="${f.out.has(x.key)}"><i style="background:${x.color}"></i>${esc(x.label)}</button>`).join("")}</div>
    <div class="ideas-grid">
      <div class="panel list"><div class="scroll-x"><table class="tbl"><thead><tr><th>Idea</th><th>Progress</th><th>Outcome</th><th class="r">Dev t</th><th class="r">Net Sharpe</th><th class="r">Val t</th><th class="r">Tokens</th></tr></thead><tbody id="idea-rows"></tbody></table></div>
        <div class="sub" style="margin-top:8px">Progress dots: proposed, thesis review, valid code, backtested, development gates, validation. Gates: dev t ≥ ${GATE.dev}, validation t ≥ ${GATE.val}.</div></div>
      <div class="panel detail" id="idea-detail"><div class="empty">Select an idea on the left.</div></div>
    </div>`;
  return {
    html, note: noteT("page", "ideas", "Page: Ideas", "#/ideas"),
    after(el) {
      ideasTable();
      const redo = () => { ideasTable(); };
      $("#f-run").onchange = e => { f.run = e.target.value; redo(); };
      $("#f-sort").onchange = e => { f.sort = e.target.value; redo(); };
      $("#f-proto").onchange = e => { f.proto = e.target.value; redo(); };
      $("#f-q").oninput = e => { f.q = e.target.value; redo(); };
      $("#f-out").onclick = e => { const b = e.target.closest("[data-o]"); if (!b) return; const k = b.dataset.o; f.out.has(k) ? f.out.delete(k) : f.out.add(k); b.setAttribute("aria-pressed", String(f.out.has(k))); redo(); };
      $("#idea-rows").onclick = e => { const tr = e.target.closest("tr[data-key]"); if (tr) ideaDetail(tr.dataset.key); };
      const first = Ideas.sel || (ideasFiltered()[0] || {}).key;
      if (first) ideaDetail(first);
    },
  };
};


/* ================================================================== LIVE RUN */
const Live = { timer: null, last: null, confirm: false, nudge: "", nudgeAudio: "", nudgeMsg: "", rec: null, lang: "en-IN" };
const liveStop = () => { if (Live.timer) { clearInterval(Live.timer); Live.timer = null; } };
const liveActive = () => App.route && App.route.name === "live";

function liveCandidateHtml(d, running) {
  const L = d.light, R = d.record, th = R.thesis || {};
  const dev = (R.dev || {}).metrics, val = (R.validation || {}).metrics;
  const steps = liveMark(pipelineSteps(d), running && L.status === "in_progress");
  const stat = (k, v) => `<div class="mini"><b>${v}</b><span>${k}</span></div>`;
  const why = (d.explain || []).map(x => `<div class="why-item"><span class="ic ${x.tone}">${TONE_ICON[x.tone] || "•"}</span><div><h4>${esc(x.title)}</h4>${x.detail ? `<p>${esc(x.detail)}</p>` : ""}${x.bullets && x.bullets.length ? `<ul>${x.bullets.map(b => `<li>${esc(b)}</li>`).join("")}</ul>` : ""}</div></div>`).join("");
  const finished = L.status !== "in_progress";
  return `<div class="panel live-cand"><div class="panel-head"><div><div class="chips">${plainChip(L.id)}${finished ? outcomeChip(L) : chip("in progress", "info")}</div><h2 style="margin-top:8px">${esc(L.name)}</h2></div>${Notes.btn(noteT("cand", L.key, `Idea: ${L.name} (${L.run} ${L.id})`, href.cand(L.run, L.id)))}</div>
    ${th.thesis ? `<p class="idea-thesis">${esc(th.thesis)}</p>` : ""}
    ${finished ? `<div class="verdict ${L.tone === "neutral" ? "" : L.tone}"><div class="bar"></div><div><h3 style="margin:0;font-size:1.05rem">${esc(L.headline)}</h3></div></div>` : ""}
    ${dev ? `<div class="minis">${stat("dev t (gate " + GATE.dev + ")", fmt.n(dev.ic_tstat_nw, 2))}${stat("rank IC", fmt.n(dev.ic_mean, 4))}${stat("net Sharpe", fmt.sg(dev.net_sharpe, 2))}${stat("turnover/day", fmt.n(dev.mean_daily_turnover, 2))}${stat("val t (gate " + GATE.val + ")", val ? fmt.n(val.ic_tstat_nw, 2) : "not run")}${stat("val net Sharpe", val ? fmt.sg(val.net_sharpe, 2) : "not run")}</div>` : ""}
    <h3 class="sec">What the system is doing with it</h3>${pipelineHtml(steps)}
    ${finished && why ? `<h3 class="sec">Why this result</h3><div class="why">${why}</div>` : ""}
    ${finished ? `<div class="chips" style="margin-top:14px"><a class="btn primary" href="${href.cand(L.run, L.id)}">Open full evidence, code and charts</a><a class="btn" href="${href.run(L.run)}">Whole run</a><a class="btn" href="#/ideas" data-ideas-run="${esc(L.run)}">See it among all ideas</a></div>` : ""}</div>`;
}

async function liveRender(box, st) {
  if (!liveActive()) return;
  const running = st.state === "running";
  const stChip = { running: chip("Running", "info"), done: chip("Finished", "good"), failed: chip("Failed", "bad"), stopped: chip("Stopped", "warn") }[st.state] || "";
  let cands = "";
  if (st.candidates && st.candidates.length) {
    const ds = await Promise.all(st.candidates.map(id => api(`candidate?run=${encodeURIComponent(st.run_id)}&id=${encodeURIComponent(id)}`).catch(() => null)));
    cands = ds.filter(Boolean).map(d => liveCandidateHtml(d, running)).join("");
  } else if (running) {
    cands = `<div class="panel"><h3 class="sec" style="margin-top:0">What the system is doing</h3>${pipelineHtml([{ agent: "s1", name: "Hypothesis agent", state: "run", head: "Thinking of a fresh idea…", det: "It reads the feature dictionary and what earlier ideas already failed, then writes a thesis." }, { agent: "s2", name: "Thesis critic", state: "wait", head: "Waiting" }, { agent: "s3", name: "Implementer", state: "wait", head: "Waiting" }, { agent: "s3", name: "Safety checks", state: "wait", head: "Waiting" }, { agent: "s3", name: "Backtest and gates", state: "wait", head: "Waiting" }, { agent: "s4", name: "Results critic", state: "wait", head: "Waiting" }, { agent: "s3", name: "Validation 2019-2021", state: "wait", head: "Waiting" }])}</div>`;
  }
  let sumLine = "";
  if (!running && st.candidates && st.candidates.length && cands) {
    const ls = await Promise.all(st.candidates.map(id => api(`candidate?run=${encodeURIComponent(st.run_id)}&id=${encodeURIComponent(id)}`).then(d => d.light).catch(() => null)));
    const ok = ls.filter(Boolean), pass = ok.filter(l => l.val_passed).length, devp = ok.filter(l => l.dev_passed).length;
    sumLine = `<div class="verdict ${pass ? "good" : devp ? "warn" : "bad"}"><div class="bar"></div><div><h3 style="margin:0;font-size:1.05rem">${ok.length} candidate${ok.length === 1 ? "" : "s"} tested: ${devp} passed the development gates, ${pass} passed validation.</h3><p class="sub" style="margin:2px 0 0">${pass ? "Passing validation is not proof. The holdout stays sealed." : "That is the expected outcome for a fresh idea on free data. Each result below says why."}</p></div></div>`;
  }
  const log = (st.log_tail || "").trim();
  const msg = st.state === "failed" ? `<div class="callout bad"><b>The run stopped with an error.</b> The last lines of the log are below. Nothing in <code>runs/</code> is deleted.</div>` : st.state === "stopped" ? `<div class="callout warn"><b>You stopped this run.</b> Whatever finished is kept in <code>runs/${esc(st.run_id)}</code>.</div>` : "";
  box.innerHTML = `<div class="panel live-head"><div class="panel-head"><div><div class="chips">${stChip}${st.mode === "mock" ? chip("MOCK, no API, not evidence", "bad") : plainChip(st.model || "default model")}${plainChip(st.protocol_label || "1-day horizon (v0.1, original)")}</div><h2 style="margin-top:8px">${esc(st.label || st.run_id)}</h2><p class="sub">${running ? "Elapsed" : "Took"} ${fmt.dur(st.elapsed)} · run folder <span class="mono">runs/${esc(st.run_id)}</span></p></div>
      <div class="chips">${running ? `<button class="btn" id="live-stop">Stop run</button>` : `<button class="btn primary" id="live-again">Run another fresh idea</button>`}${Notes.btn(noteT("run", st.run_id, "Live run " + st.run_id, href.run(st.run_id)))}</div></div>${msg}${sumLine}
      <details class="fold" ${st.state === "failed" ? "open" : ""}><summary>Raw log</summary><pre class="code" style="max-height:260px;overflow:auto">${esc(log || "(no output yet)")}</pre><div class="sub">command: python ${esc(st.cmd || "")}</div></details></div>${cands}`;
  Notes.refreshBadges();
}

Pages.live = async () => {
  liveStop();
  let [pf, st] = await Promise.all([api("live/preflight"), api("live/status")]);
  try { const o = await api("overview"); Ideas.runs = o.runs; } catch (e) { /* ignore */ }
  const html = `<div class="head-row"><div><h1 class="title sm">Run live</h1><p class="lede" style="margin:0">Press the button and the agents propose one fresh idea and take it through the whole pipeline while you watch. The same code, gates and budgets as every other run.</p></div></div>
    <div id="live-setup"></div><div id="live-box"></div>`;
  return {
    html, note: noteT("page", "live", "Page: Run live", "#/live"),
    after(el) {
      const setup = $("#live-setup"), box = $("#live-box");
      const drawSetup = (stNow) => {
        const busy = stNow && stNow.state && stNow.state !== "idle";
        setup.innerHTML = busy ? "" : `<div class="panel"><div class="panel-head"><div><h2>Start a run</h2><p class="sub">One new idea per press. It is saved in <span class="mono">alpha_lab/runs</span> like every other run, kept even if it fails.</p></div></div>
          <ul class="checks">${pf.checks.map(c => `<li class="${c.ok ? "ok" : "no"}"><span>${c.ok ? "✓" : "✕"}</span><div><b>${esc(c.label)}</b>${c.detail && !c.ok ? `<div class="sd">${esc(c.detail)}</div>` : ""}</div></li>`).join("")}</ul>
          <div class="toolbar"><label>Horizon <select id="live-proto">${(pf.protocols || [{ id: "v01", label: "1-day horizon (v0.1, original)", available: true }]).map(p => `<option value="${esc(p.id)}" ${(Live.proto || "v01") === p.id ? "selected" : ""} ${p.available ? "" : "disabled"}>${esc(p.label)}${p.available ? "" : " (not installed)"}</option>`).join("")}</select></label>
            <span class="sub" style="margin:0">${({ v05: "Predicts 5-day returns on a point-in-time S&P 500 universe (no survivorship look-ahead). The book is smoothed to cut trading costs, 1/5 of it re-formed each day, and an idea must also show a significant net profit (t of at least 1.64 on dev, 1.28 on validation). Gates: IC t of at least 2.33 on dev and 1.28 on validation. Uses memory of earlier runs and 6 research-paper cards. Needs the public-data file from fetch-ext." })[Live.proto || "v01"] || "The original setting: predicts next-day returns and re-forms the whole book every day."}</span></div>
          <div class="toolbar"><label>Model <input type="text" id="live-model" value="${esc(pf.default_model || "")}" placeholder="model name" style="min-width:180px"></label>
            <span class="sub" style="margin:0">Taken from your earlier real runs. Change it only if you know the name is valid.</span></div>
          <div class="toolbar"><label>Python <input type="text" id="live-py" value="${esc(Live.py || pf.python || "")}" placeholder="path to the python you use for alpha_lab" style="min-width:380px"></label><button class="btn small" id="live-recheck">Re-check</button></div>
          <div class="panel" style="margin:10px 0"><h3 style="margin:0 0 4px">Your nudge (optional)</h3><p class="sub" style="margin:0 0 6px">Type a direction, or dictate it with your browser's speech recognition (Chrome or Safari). The idea agent combines it with the research-paper cards and its own memory; it is not an order and it does not change any gate. The run is labelled <i>human-guided</i>. Real runs only.</p>
            <textarea id="live-nudge" rows="3" maxlength="2000" style="width:100%" placeholder="e.g. Look for something around oil-price shocks and how attention or trading activity reacts, but keep turnover low.">${esc(Live.nudge || "")}</textarea>
            <div class="chips" style="margin-top:6px"><button class="btn small" id="nudge-rec">${Live.rec ? "■ Stop dictation" : "🎙 Speak your nudge"}</button><label class="sub" style="margin:0">Language <select id="nudge-lang"><option value="en-IN" ${Live.lang === "hi-IN" ? "" : "selected"}>English (India)</option><option value="en-US" ${Live.lang === "en-US" ? "selected" : ""}>English (US)</option><option value="hi-IN" ${Live.lang === "hi-IN" ? "selected" : ""}>Hindi</option></select></label><button class="btn small" id="nudge-clear">Clear</button><span class="sub" id="nudge-msg" style="margin:0">${esc(Live.nudgeMsg || "")}</span></div></div></div>
          ${pf.ready_real ? "" : `<div class="callout bad"><b>The real run is switched off because a check above failed.</b> Fix the ✕ item, then press Re-check. The dry run still works.</div>`}
          ${Live.confirm ? `<div class="callout warn"><b>This calls the OpenAI API.</b> Setting: <b>${({ v05: "5 days, point-in-time S&P 500, smoothed book + net P&L gate (v0.5), with paper cards" })[Live.proto || "v01"] || "1 day (v0.1)"}</b>. One idea usually uses about 10–25k tokens and takes one to three minutes. The run is capped at 1 new idea.${Live.nudge ? ` It is <b>human-guided</b> by your nudge: “${esc(Live.nudge.slice(0, 160))}${Live.nudge.length > 160 ? "…" : ""}”.` : ""} Start?<div class="chips" style="margin-top:10px"><button class="btn primary" id="live-go">Yes, start the run</button><button class="btn" id="live-cancel">Cancel</button></div></div>` :
          `<div class="chips"><button class="btn primary big" id="live-ask" ${pf.ready_real ? "" : "disabled"}>Run a fresh idea</button><button class="btn" id="live-mock" ${pf.ready_mock ? "" : "disabled"} title="Scripted demo of the loop. No API call, no cost. Not evidence.">Dry run (mock, no cost)</button></div>`}
          <div id="live-err"></div></div>`;
      };
      const start = async (mode) => {
        const model = ($("#live-model") || {}).value || "", python = ($("#live-py") || {}).value || "";
        Live.py = python;
        try { await apiWrite("POST", "live/start", { mode, model, python, protocol: Live.proto || "v01", confirm: mode === "openai", nudge: Live.nudge || "", nudge_audio: Live.nudgeAudio || "" }); Live.confirm = false; poll(); }
        catch (e) { $("#live-err") && ($("#live-err").innerHTML = `<div class="callout bad">Could not start: ${esc(e.message)}. Run the preflight list above and fix any ✕.</div>`); }
      };
      el.addEventListener("input", e => { if (e.target.id === "live-nudge") { Live.nudge = e.target.value; } });
      el.addEventListener("change", e => { if (e.target.id === "nudge-lang") Live.lang = e.target.value; });
      el.addEventListener("change", e => { if (e.target.id === "live-proto") { Live.proto = e.target.value; Live.confirm = false; drawSetup(Live.last); } });
      el.addEventListener("click", async e => {
        const id = e.target.id;
        if (id === "nudge-clear") { Live.nudge = ""; Live.nudgeAudio = ""; Live.nudgeMsg = ""; drawSetup(Live.last); }
        else if (id === "nudge-rec") {
          if (Live.rec) { Live.rec.stop(); return; }
          const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
          if (!SR) { Live.nudgeMsg = "This browser has no speech recognition. Use Chrome or Safari, or type the nudge."; drawSetup(Live.last); return; }
          const r = new SR(); r.lang = Live.lang || "en-IN"; r.continuous = true; r.interimResults = false; Live.rec = r; Live.nudgeMsg = "Listening… press Stop when done, then check the text.";
          r.onresult = ev => { for (let i = ev.resultIndex; i < ev.results.length; i++) if (ev.results[i].isFinal) Live.nudge = ((Live.nudge ? Live.nudge + " " : "") + ev.results[i][0].transcript.trim()).trim(); const t = $("#live-nudge"); if (t) t.value = Live.nudge; };
          r.onerror = ev => { Live.nudgeMsg = "Speech recognition error: " + ev.error + (ev.error === "not-allowed" ? " (allow the microphone for this page)" : ""); };
          r.onend = () => { Live.rec = null; if (!/error/.test(Live.nudgeMsg)) Live.nudgeMsg = "Done. Check and edit the text before you run."; drawSetup(Live.last); };
          try { r.start(); } catch (err) { Live.rec = null; Live.nudgeMsg = "Could not start: " + err.message; }
          drawSetup(Live.last);
        }
        else if (id === "live-ask") { Live.confirm = true; drawSetup(Live.last); }
        else if (id === "live-cancel") { Live.confirm = false; drawSetup(Live.last); }
        else if (id === "live-recheck") { Live.py = ($("#live-py") || {}).value || ""; try { pf = await apiWrite("POST", "live/preflight", { python: Live.py }); } catch (err) { /* ignore */ } drawSetup(Live.last); }
        else if (id === "live-go") start("openai");
        else if (id === "live-mock") start("mock");
        else if (id === "live-stop") { try { await apiWrite("POST", "live/stop"); } catch (err) { /* ignore */ } poll(); }
        else if (id === "live-again") { Live.last = Object.assign({}, Live.last, { state: "idle" }); drawSetup(Live.last); window.scrollTo(0, 0); }
        const a = e.target.closest && e.target.closest("[data-ideas-run]"); if (a) { Ideas.f.run = a.dataset.ideasRun; Ideas.sel = a.dataset.ideasRun + "/C001"; }
      });
      let busy = false;
      const poll = async () => {
        if (!liveActive()) { liveStop(); return; }
        if (busy) return; busy = true;
        try {
          const s = await api("live/status"); Live.last = s;
          if (s.state === "idle") { box.innerHTML = ""; drawSetup(s); }
          else { drawSetup(s); await liveRender(box, s); }
          if (s.state === "running" && !Live.timer) Live.timer = setInterval(poll, 2000);
          if (s.state !== "running") liveStop();
        } catch (e) { /* server busy: try next tick */ } finally { busy = false; }
      };
      drawSetup(st); poll();
    },
  };
};
