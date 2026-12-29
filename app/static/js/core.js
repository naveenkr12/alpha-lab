/* core: helpers, api, router, theme, tooltip, tiny markdown */
"use strict";

const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const fmt = {
  n(x, d) { d = d == null ? 2 : d; return x == null || isNaN(x) ? "–" : Number(x).toFixed(d); },
  sg(x, d) { d = d == null ? 2 : d; if (x == null || isNaN(x)) return "–"; return (x > 0 ? "+" : x < 0 ? "−" : "") + Math.abs(x).toFixed(d); },
  int(x) { return x == null || isNaN(x) ? "–" : Math.round(x).toLocaleString("en-US"); },
  pct(x, d) { return x == null || isNaN(x) ? "–" : (x * 100).toFixed(d == null ? 0 : d) + "%"; },
  k(x) { if (x == null || isNaN(x)) return "–"; if (x >= 1e6) return (x / 1e6).toFixed(2) + "M"; if (x >= 1e3) return (x / 1e3).toFixed(x >= 1e5 ? 0 : 1) + "k"; return String(Math.round(x)); },
  dur(s) { if (s == null || isNaN(s)) return "–"; if (s < 90) return Math.round(s) + " s"; const m = s / 60; if (m < 90) return m.toFixed(m < 10 ? 1 : 0) + " min"; return (m / 60).toFixed(1) + " h"; },
  when(ts) { if (!ts) return ""; const d = new Date(ts * 1000); return d.toLocaleDateString("en-US", { month: "short", day: "numeric" }) + ", " + d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }); },
};

const TONE_ICON = { good: "✓", bad: "✕", warn: "!", info: "i", neutral: "•" };
const chip = (text, tone, extra) => `<span class="chip ${tone || ""} ${extra || ""}"><i>${TONE_ICON[tone] || ""}</i>${esc(text)}</span>`;
const plainChip = text => `<span class="chip plain">${esc(text)}</span>`;
const kindChip = k => ({
  real: chip("Real run", "info"), ablation: chip("Ablation", "neutral"), placebo: chip("Null world (placebo)", "warn"), mock: chip("MOCK, not LLM evidence", "bad"),
}[k] || plainChip(k));

async function api(path) {
  const r = await fetch("/api/" + path, { cache: "no-store" });
  if (!r.ok) { const e = new Error("HTTP " + r.status); e.status = r.status; throw e; }
  const j = await r.json();
  if (path === "overview" && j && j.gates && typeof GATE !== "undefined") GATE = j.gates;
  return j;
}
async function apiWrite(method, path, body) {
  const r = await fetch("/api/" + path, { method, cache: "no-store", headers: { "Content-Type": "application/json", "X-AlphaLab": "1" }, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private window: fine */ } },
};

/* ---------- tiny markdown (input is escaped first) */
function inlineMd(s) {
  return s.replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>");
}
function md(src) {
  const lines = String(src || "").replace(/\r/g, "").split("\n");
  let out = "", i = 0;
  while (i < lines.length) {
    const raw = lines[i], t = raw.trim();
    if (!t) { i++; continue; }
    let m;
    if ((m = /^(#{1,4})\s+(.*)$/.exec(t))) { const lv = Math.min(m[1].length, 3); out += `<h${lv}>${inlineMd(esc(m[2]))}</h${lv}>`; i++; continue; }
    if (t.startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) { rows.push(lines[i].trim()); i++; }
      const cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const body = rows.filter(r => !/^\|[\s:|-]+\|?$/.test(r));
      if (body.length) {
        out += `<div class="scroll-x"><table class="tbl"><thead><tr>${cells(body[0]).map(c => `<th>${inlineMd(esc(c))}</th>`).join("")}</tr></thead><tbody>`;
        body.slice(1).forEach(r => { out += `<tr>${cells(r).map(c => `<td>${inlineMd(esc(c))}</td>`).join("")}</tr>`; });
        out += "</tbody></table></div>";
      }
      continue;
    }
    if (/^([-*]|\d+\.)\s+/.test(t)) {
      const ord = /^\d+\./.test(t); const tag = ord ? "ol" : "ul"; out += `<${tag}>`;
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) { out += `<li>${inlineMd(esc(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, "")))}</li>`; i++; }
      out += `</${tag}>`; continue;
    }
    if (t.startsWith("```")) { i++; let code = ""; while (i < lines.length && !lines[i].trim().startsWith("```")) { code += lines[i] + "\n"; i++; } i++; out += `<pre class="code">${esc(code)}</pre>`; continue; }
    let para = t; i++;
    while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\||[-*]\s|\d+\.\s|```)/.test(lines[i].trim())) { para += " " + lines[i].trim(); i++; }
    out += `<p>${inlineMd(esc(para))}</p>`;
  }
  return out;
}

/* ---------- tooltip (any element with data-tip) */
const Tip = {
  el: null,
  init() {
    this.el = $("#tip");
    document.addEventListener("mousemove", e => {
      const t = e.target.closest ? e.target.closest("[data-tip]") : null;
      if (!t) { this.el.classList.remove("on"); return; }
      this.el.textContent = t.getAttribute("data-tip");
      this.el.classList.add("on");
      const w = this.el.offsetWidth, h = this.el.offsetHeight;
      let x = e.clientX + 14, y = e.clientY + 16;
      if (x + w > innerWidth - 8) x = e.clientX - w - 14;
      if (y + h > innerHeight - 8) y = e.clientY - h - 14;
      this.el.style.left = Math.max(6, x) + "px"; this.el.style.top = Math.max(6, y) + "px";
    });
    document.addEventListener("mouseleave", () => this.el.classList.remove("on"));
    document.addEventListener("scroll", () => this.el.classList.remove("on"), true);
  },
};

/* ---------- app shell */
const NAV = [
  ["ideas", "Ideas"], ["live", "Run live"], ["story", "Story"], ["design", "Design"], ["runs", "Runs"], ["failures", "Failure lab"],
  ["trust", "Trust tests"], ["compare", "Compare"], ["holdout", "Holdout"], ["notes", "Notes"], ["docs", "Docs"],
];
const App = {
  route: { name: "ideas", args: [] },
  noteTarget: null,
  async start() {
    Tip.init();
    this.renderTabs();
    $("#btn-theme").onclick = () => {
      const cur = document.documentElement.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      const next = cur === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next); store.set("alab-theme", next);
    };
    const pbtn = $("#btn-present");
    const syncP = () => pbtn.setAttribute("aria-pressed", document.documentElement.classList.contains("present") ? "true" : "false");
    pbtn.onclick = () => { document.documentElement.classList.toggle("present"); store.set("alab-present", document.documentElement.classList.contains("present") ? "1" : "0"); syncP(); };
    syncP();
    document.addEventListener("keydown", e => {
      if (/^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || "")) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "p") pbtn.click();
      else if (e.key === "n") Notes.openFor(App.noteTarget);
      else if (e.key === "Escape") Notes.close();
      else if (/^[1-9]$/.test(e.key) && NAV[+e.key - 1]) location.hash = "#/" + NAV[+e.key - 1][0];
    });
    await Notes.load();
    window.addEventListener("hashchange", () => this.render());
    this.render();
  },
  renderTabs() {
    $("#tabs").innerHTML = NAV.map(([k, label], i) =>
      `<a href="#/${k}" data-nav="${k}" title="Press ${i + 1}">${esc(label)}${k === "notes" ? '<span class="badge" id="nav-count" hidden></span>' : ""}</a>`).join("");
  },
  parse() {
    const h = (location.hash || "#/ideas").replace(/^#\/?/, "");
    const parts = h.split("?")[0].split("/").filter(Boolean).map(decodeURIComponent);
    return { name: parts[0] || "ideas", args: parts.slice(1) };
  },
  async render() {
    const r = this.parse(); this.route = r;
    const main = $("#main");
    const nav = r.name === "run" || r.name === "cand" ? "runs" : r.name;
    $$("#tabs a").forEach(a => a.classList.toggle("on", a.dataset.nav === nav));
    if (typeof liveStop === "function" && r.name !== "live") liveStop();
    const page = Pages[r.name];
    window.scrollTo(0, 0);
    if (!page) { main.innerHTML = `<div class="err"><h2>Page not found</h2><p><a href="#/ideas">Back to Ideas</a></p></div>`; return; }
    main.innerHTML = `<div class="loading">Loading…</div>`;
    this.noteTarget = { type: "page", key: r.name, label: "Page: " + (NAV.find(n => n[0] === r.name) || [0, r.name])[1], href: "#/" + r.name };
    try {
      const res = await page(...r.args);
      if (this.parse().name !== r.name) return; // user navigated away while loading
      main.innerHTML = res.html;
      if (res.note) this.noteTarget = res.note;
      if (res.after) res.after(main);
      Notes.refreshBadges();
    } catch (e) {
      console.error(e);
      main.innerHTML = `<div class="err"><h2>Could not load this page</h2><p class="muted">${esc(e.message || e)}</p><p>Check that <code>server.py</code> is still running, then <a href="javascript:location.reload()">reload</a>.</p></div>`;
    }
  },
};
