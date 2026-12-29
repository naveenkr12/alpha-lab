/* reviewer notes: pinned to any page, run, candidate or case study. Stored by the server in data/comments.json */
"use strict";

const TAGS = {
  strength: { label: "Strength", tone: "good", hint: "A result or design choice that holds up" },
  concern: { label: "Concern", tone: "warn", hint: "Something that worries me" },
  question: { label: "Question", tone: "info", hint: "I would ask the author about this" },
  idea: { label: "Idea", tone: "llm", hint: "A way to improve it" },
};

const Notes = {
  items: [],
  target: null,
  tag: "question",
  scope: "here",
  async load() {
    try { this.items = await api("comments"); } catch (e) { this.items = []; }
    this.refreshBadges();
  },
  tkey: t => (t ? t.type + ":" + t.key : ""),
  for(t) { const k = this.tkey(t); return this.items.filter(c => this.tkey(c.target) === k); },
  open_count() { return this.items.filter(c => !c.resolved).length; },

  /* a small button to put next to any section title */
  btn(t) {
    const n = this.for(t).length;
    return `<button class="note-btn ${n ? "has" : ""}" data-note='${esc(JSON.stringify(t))}' title="Add or read notes on this">✎ ${n ? n + (n === 1 ? " note" : " notes") : "Note"}</button>`;
  },
  refreshBadges() {
    $$(".note-btn[data-note]").forEach(b => {
      let t; try { t = JSON.parse(b.getAttribute("data-note")); } catch (e) { return; }
      const n = this.for(t).length;
      b.classList.toggle("has", n > 0);
      b.textContent = "✎ " + (n ? n + (n === 1 ? " note" : " notes") : "Note");
    });
    const open = this.open_count();
    const nav = $("#nav-count"); if (nav) { nav.hidden = !open; nav.textContent = open; }
    const fab = $("#fab-count"); if (fab) { fab.hidden = !open; fab.textContent = open; }
  },

  openFor(t) {
    this.target = t || App.noteTarget || { type: "page", key: "story", label: "Page: Story", href: "#/story" };
    this.scope = "here";
    this.render();
    $("#drawer").classList.add("open"); $("#scrim").classList.add("open"); $("#drawer").setAttribute("aria-hidden", "false");
    setTimeout(() => { const ta = $("#note-text"); if (ta) ta.focus(); }, 180);
  },
  close() { $("#drawer").classList.remove("open"); $("#scrim").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true"); },

  render() {
    const t = this.target, list = this.scope === "here" ? this.for(t) : this.items.slice().sort((a, b) => b.ts - a.ts);
    const author = store.get("alab-author", "");
    $("#drawer").innerHTML = `
      <div class="drawer-head"><div><h3>Reviewer notes</h3><div class="sub" style="margin:2px 0 0">On: ${esc(t.label || t.key)}</div></div><button class="btn small" id="note-close" aria-label="Close notes">Close</button></div>
      <div class="drawer-body">
        <div class="composer">
          <div class="tagpick" role="group" aria-label="Kind of note">${Object.entries(TAGS).map(([k, v]) => `<button data-tag="${k}" aria-pressed="${this.tag === k}" title="${esc(v.hint)}">${esc(v.label)}</button>`).join("")}</div>
          <textarea id="note-text" placeholder="What do you see? Why is this result good or bad?" maxlength="2000"></textarea>
          <div class="row"><input type="text" id="note-author" placeholder="Your name" value="${esc(author)}" maxlength="40" aria-label="Your name"><button class="btn primary" id="note-save">Save note</button></div>
        </div>
        <div class="seg" style="margin-bottom:10px"><button data-scope="here" aria-pressed="${this.scope === "here"}">This item (${this.for(t).length})</button><button data-scope="all" aria-pressed="${this.scope === "all"}">Everything (${this.items.length})</button></div>
        ${list.length ? list.map(c => this.noteHtml(c)).join("") : `<div class="empty">No notes here yet.<br>Write the first one above.</div>`}
      </div>`;
  },
  noteHtml(c) {
    const tg = TAGS[c.tag] || TAGS.question;
    return `<div class="note ${c.resolved ? "resolved" : ""}" data-id="${c.id}">
      <div class="meta"><span class="chip ${tg.tone}">${esc(tg.label)}</span><span>${esc(c.author)}</span><span>${esc(fmt.when(c.ts))}</span>${this.scope === "all" && c.target.href ? `<a href="${esc(c.target.href)}" data-close>${esc(c.target.label || c.target.key)}</a>` : ""}</div>
      <p>${esc(c.text)}</p>
      <div class="acts"><button data-act="resolve">${c.resolved ? "Reopen" : "Mark resolved"}</button><button data-act="delete">Delete</button></div></div>`;
  },
  async save() {
    const text = $("#note-text").value.trim(); if (!text) { $("#note-text").focus(); return; }
    const author = $("#note-author").value.trim(); store.set("alab-author", author);
    try {
      const item = await apiWrite("POST", "comments", { text, tag: this.tag, author, target: this.target });
      this.items.push(item); this.render(); this.refreshBadges(); this.rerenderNoteList();
    } catch (e) { alert("Could not save the note. Is server.py still running?"); }
  },
  rerenderNoteList() { if (App.route.name === "notes") App.render(); },
};

document.addEventListener("click", async e => {
  const nb = e.target.closest && e.target.closest(".note-btn[data-note]");
  if (nb) { try { Notes.openFor(JSON.parse(nb.getAttribute("data-note"))); } catch (err) { /* ignore */ } return; }
  if (e.target.id === "fab") { Notes.openFor(App.noteTarget); return; }
  if (e.target.id === "scrim" || e.target.id === "note-close") { Notes.close(); return; }
  const dr = e.target.closest && e.target.closest("#drawer");
  if (!dr) return;
  const tag = e.target.closest("[data-tag]"); if (tag) { Notes.tag = tag.dataset.tag; $$("[data-tag]", dr).forEach(b => b.setAttribute("aria-pressed", String(b.dataset.tag === Notes.tag))); return; }
  const sc = e.target.closest("[data-scope]"); if (sc) { const keep = $("#note-text").value; Notes.scope = sc.dataset.scope; Notes.render(); $("#note-text").value = keep; return; }
  if (e.target.id === "note-save") { Notes.save(); return; }
  if (e.target.closest("[data-close]")) { Notes.close(); return; }
  const act = e.target.closest("[data-act]");
  if (act) {
    const id = act.closest(".note").dataset.id;
    try {
      if (act.dataset.act === "resolve") { const u = await apiWrite("POST", "comments/" + id + "/resolve"); Notes.items = Notes.items.map(c => c.id === id ? u : c); }
      else if (act.dataset.act === "delete") {
        if (act.dataset.confirm !== "1") { act.dataset.confirm = "1"; act.textContent = "Really delete?"; return; }
        await apiWrite("DELETE", "comments/" + id); Notes.items = Notes.items.filter(c => c.id !== id);
      }
      const keep = $("#note-text") ? $("#note-text").value : ""; Notes.render(); if ($("#note-text")) $("#note-text").value = keep; Notes.refreshBadges(); Notes.rerenderNoteList();
    } catch (err) { /* server gone: leave UI as is */ }
  }
});
document.addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && e.target.id === "note-text") Notes.save(); });
