"use strict";

// Keep private, unsaved text in this tab only. Bind each buffer to its original
// revision even across automatic refreshes and trips to the signal explorer.
const renderSubmissions = (() => {
  const buffers = new Map(), pending = new Set();
  const stages = {
    detected:"Detected", investigating:"Investigating", novelty_review:"Novelty review",
    internal_review:"Internal review", drafting:"Drafting", inconclusive:"Inconclusive",
    false_positive:"False positive", unavailable:"Unavailable"
  };
  const states = {blocked:"Blocked", missing:"Missing", review:"Review", present:"Present"};
  let active = null, current = null, request, filter = "all", initialized = false;
  const path = id => "/api/submissions/" + encodeURIComponent(id);
  const changed = (a, b) => a.revision !== b.revision || a.evidence_id !== b.evidence_id;

  function checklist(record) {
    const open = new Set(Array.from($("case-checks").querySelectorAll("details[open]"), d => d.dataset.check));
    const initial = !$("case-checks").childElementCount;
    const list = empty($("case-checks"));
    const counts = {all:record.checks.length};
    for (const row of record.checks) counts[row.state] = (counts[row.state] || 0) + 1;
    if (!counts[filter]) filter = "all";
    const bar = empty($("case-filters"));
    for (const [key, name] of Object.entries({all:"All", ...states})) {
      if (!counts[key]) continue;
      const btn = add(bar, "button", name + " " + counts[key], "cs-" + key);
      btn.setAttribute("aria-pressed", key === filter);
      btn.onclick = () => {
        filter = key;
        checklist(record);
        bar.querySelector(".cs-" + key).focus({preventScroll:true});
      };
    }
    for (const c of record.checks) {
      if (filter !== "all" && filter !== c.state) continue;
      const d = add(list, "details", null, "cs-" + c.state);
      d.dataset.check = c.key;
      const head = add(d, "summary");
      icon(head, "angle");
      add(head, "span", c.label);
      add(head, "span", states[c.state], "badge");
      add(d, "p", c.detail, "fine");
      d.open = open.has(c.key) || filter !== "all" || (initial && c.key === "catalog" && c.state === "blocked");
      d.ontoggle = expansion;
    }
    expansion();
  }

  function expansion() {
    const all = !$("case-checks").querySelector("details:not([open])");
    text("case-toggle", all ? "Collapse all" : "Expand all");
    $("case-toggle").setAttribute("aria-expanded", all);
  }

  function projections(record) {
    const box = empty($("case-windows"));
    const timing = record.checks.find(c => c.key === "timing");
    add(box, "p", timing.detail, "fine flag");
    if (!record.windows.length) return;
    const grid = add(box, "div", null, "projection-grid");
    for (const w of record.windows) {
      const tick = add(grid, "div");
      add(tick, "span", "Cycle " + w.cycle, "eyebrow");
      add(tick, "strong", fmt(w.epoch_bjd_tdb, 5));
      add(tick, "div", "Start  " + fmt(w.start_bjd_tdb, 5));
      add(tick, "div", "End    " + fmt(w.end_bjd_tdb, 5));
    }
    add(box, "p", "Illustrative box widths only. Timing drift is unbounded here. Do not use these times to schedule observations.", "fine");
  }

  function journal(record, saved) {
    text("case-revision", "Rev " + record.revision);
    text("case-current", "Current stage · " + stages[record.stage]);
    const log = empty($("case-history"));
    for (const entry of record.history.slice().reverse()) {
      const item = add(log, "li");
      add(item, "time", when(entry.created) + " UTC  /  r" + entry.revision);
      add(item, "strong", stages[entry.stage]);
      add(item, "p", entry.note);
      if (entry.reference) add(item, "p", entry.reference, "citation");
      const detail = add(item, "details");
      add(detail, "summary", "Evidence · " + entry.evidence_id.slice(0,12));
      add(detail, "p", entry.evidence_id);
    }
    if (!record.history.length) add(log, "li", "No entries yet. Saved decisions are permanent.", "fine");
    const draft = buffers.get(record.run);
    for (const field of $("case-form").elements) field.disabled = pending.has(record.run);
    const select = empty($("case-stage"));
    for (const key of record.stages) select.add(new Option(stages[key], key));
    select.value = draft?.stage ?? record.stage;
    $("case-note").value = draft?.note ?? "";
    $("case-reference").value = draft?.reference ?? "";
    text("case-feedback", saved ? "Saved locally." : draft ? "Unsaved entry" : "");
    const conflict = draft && changed(draft, record);
    const msg = $("case-message");
    empty(msg);
    if (conflict) {
      msg.append("The case changed while you were editing. Review the evidence and history before saving. ");
      const accept = add(msg, "button", "Use latest revision");
      accept.onclick = () => {
        buffers.set(record.run, fields(record));
        journal(record, false);
      };
    } else if (record.stale) {
      msg.textContent = "The evidence has changed since the last entry. Check the updated measurements before continuing.";
    }
    $("case-save").disabled = Boolean(conflict || pending.has(record.run));
  }

  function fields(record) {
    return {
      revision:record.revision, evidence_id:record.evidence_id, stage:$("case-stage").value,
      note:$("case-note").value, reference:$("case-reference").value
    };
  }

  function index(record) {
    const grid = empty($("case-index"));
    const touched = record.cases.filter(item => item.revision > 0).length;
    text("case-browser-title", "Browse cases  ·  " + touched + " of " + record.cases.length + " annotated");
    $("case-browser").hidden = false;
    for (const item of record.cases) {
      const run = data.reports.find(r => r.id === item.run);
      if (!run) continue;
      const link = add(grid, "a");
      link.href = "#submissions/" + run.id;
      if (item.run === record.run) link.setAttribute("aria-current","true");
      link.onclick = () => { $("case-browser").open = false; };
      add(link, "strong", runLabel(run));
      add(link, "span", stages[item.stage] + (item.revision ? " · r" + item.revision : ""));
      add(link, "time", item.updated ? when(item.updated) + " UTC" : "TIC " + run.tic);
    }
  }

  function display(record, saved = false) {
    current = record;
    index(record);
    $("case-work").hidden = false;
    $("case-export").disabled = false;
    text("case-time", "Checked " + when(record.as_of) + " UTC · Counts describe evidence only.");
    text("case-fingerprint", "Evidence fingerprint · " + record.evidence_id);
    checklist(record);
    projections(record);
    journal(record, saved);
  }

  async function reload(id, force) {
    request?.abort();
    request = new AbortController();
    const {signal} = request;
    try {
      const res = await fetch(path(id), {signal, cache:"no-store"});
      if (!res.ok) throw Error();
      const next = await res.json();
      if (signal.aborted || id !== active || pending.has(id)) return;
      if (!current || changed(current, next) || force || next.as_of - current.as_of > 3600) display(next);
      else if (JSON.stringify(next.cases) !== JSON.stringify(current.cases)) {
        current.cases = next.cases;
        index(next);
      }
    } catch {
      if (signal.aborted) return;
      current = null;
      $("case-browser").hidden = true;
      $("case-work").hidden = $("case-export").disabled = true;
      text("case-message", "Could not verify this control or its history. Refresh to retry.");
    }
  }

  async function save(e) {
    e.preventDefault();
    if (!current || pending.has(active) || $("case-save").disabled) return;
    const id = active, body = fields(current);
    if (!body.note.trim()) {
      text("case-feedback", "Record a reason first.");
      $("case-note").focus();
      return;
    }
    const version = buffers.get(id);
    request?.abort();
    pending.add(id);
    for (const field of $("case-form").elements) field.disabled = true;
    text("case-feedback", "Saving…");
    try {
      const record = await post(path(id), body);
      if (version === buffers.get(id)) buffers.delete(id);
      pending.delete(id);
      if (active === id) display(record, !buffers.has(id));
    } catch (err) {
      pending.delete(id);
      if (active !== id) return;
      if (err.status === 409) await reload(id, true);
      else {
        for (const field of $("case-form").elements) field.disabled = false;
        text("case-feedback", err.status === 422 ? "Check your entry for invalid characters." : "Save unverified. Refresh and check the history.");
      }
    }
  }

  async function download() {
    const record = current;
    if (!record) return;
    const {run, revision, evidence_id, as_of} = record;
    const query = new URLSearchParams({revision, evidence_id, as_of});
    $("case-export").disabled = true;
    try {
      const res = await fetch("/submissions/" + run + "/draft.zip?" + query);
      if (!res.ok || res.headers.get("content-type") !== "application/zip") throw Error();
      const blob = await res.blob();
      if (active !== run || !current || changed(current, record)) return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "rehearsal-" + run.slice(0,12) + "-r" + revision + ".zip";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch {
      if (active === run) text("case-feedback", "Draft unavailable. Refresh and verify the case.");
    } finally {
      if (active === run && current) $("case-export").disabled = false;
    }
  }

  function init() {
    initialized = true;
    $("case-run").onchange = () => choose($("case-run").value);
    $("case-toggle").onclick = () => {
      const expand = $("case-toggle").getAttribute("aria-expanded") !== "true";
      for (const row of $("case-checks").children) row.open = expand;
      expansion();
    };
    $("case-form").oninput = () => {
      if (!current) return;
      const original = buffers.get(active) || current;
      buffers.set(active, fields(original));
      text("case-feedback", "Unsaved entry");
    };
    $("case-form").onsubmit = save;
    $("case-export").onclick = download;
  }

  return function(data, requested, force) {
    if (!initialized) init();
    const reports = data.reports.filter(r => r.state === "completed");
    const picker = $("case-run");
    const run = reports.find(r => r.id === requested) || (!location.hash.includes("/") && reports[0]);
    if (picker.length !== reports.length || reports.some((r,i) => picker.options[i].value !== r.id)) {
      empty(picker);
      for (const r of reports) {
        const name = r.reference.name.replace(/ signal 1$/, "");
        picker.add(new Option(name + "  ·  S" + r.sectors.join(" + S"), r.id));
      }
    }
    picker.value = run?.id || "";
    picker.disabled = !reports.length;
    $("case-review").hidden = !run;
    if (!run || active !== run.id) {
      request?.abort();
      current = null;
      $("case-browser").hidden = true;
      active = run?.id;
      filter = "all";
      empty($("case-checks"));
      empty($("case-outcome"));
      $("case-work").hidden = $("case-export").disabled = true;
      text("case-id", run ? "TIC " + run.tic + "  /  " + run.id.slice(0,10) : "No selection");
      if (!run) {
        text("case-message", reports.length ? "Run unavailable. Choose a completed control." : "No completed control reports yet.");
        return;
      }
      statusBadge($("case-outcome"), run);
      $("case-review").href = "#review/" + run.id;
      text("case-message", "Verifying evidence…");
    }
    if (!pending.has(run.id)) reload(run.id, force);
  };
})();
