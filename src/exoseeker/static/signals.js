"use strict";

// A pending edit remains attached to the exact revision the reviewer inspected.
const renderSignals = (() => {
  let active, snapshot, edit, message = "", drawn = "";
  const caption = d => d.algorithm + " · " + sectorLabel(d) + " · " + fmt(d.period_d, 8, " d");
  const short = key => key.slice(0, 10);
  const count = n => n + (n === 1 ? " detection" : " detections");
  function button(parent, label, handler, cls) {
    const node = add(parent, "button", label, cls);
    node.type = "button";
    node.onclick = handler;
    return node;
  }
  function badge(parent, priority) {
    add(parent, "span", priority[0].toUpperCase() + priority.slice(1), "badge sg-" + priority);
  }
  function choose(group) {
    if (edit) return;
    active = group;
    message = "";
    draw();
    $("sg-title").focus();
  }

  function showHistory(parent, signals) {
    const details = add(parent, "details", null, "sg-history");
    add(details, "summary", "All membership changes · " + signals.history.length);
    const feed = add(details, "ol", null, "feed");
    for (const e of [...signals.history].reverse()) {
      const row = add(feed, "li");
      add(row, "time", when(e.created) + " UTC · Revision " + e.id);
      add(row, "strong", ({merge:"Merge",split:"Split",associate:"Association",seed:"Initial group"})[e.action]);
      add(row, "p", [e.src, e.dst].filter(Boolean).join(" → "), "sg-code");
      add(row, "p", e.reason);
      const records = add(row, "details");
      add(records, "summary", e.detections.length + " detection ID" + (e.detections.length === 1 ? "" : "s"));
      for (const id of e.detections) add(records, "p", id, "sg-code");
      add(records, "p", "Rule · " + e.rule);
    }
  }

  function showRelations(parent, group, signals) {
    const matches = signals.relations.filter(r => r.left === group.id || r.right === group.id);
    if (!matches.length) return;
    const region = add(parent, "details", null, "sg-compare");
    region.open = true;
    add(region, "summary", "Related detections in other groups · " + matches.length);
    for (const {left, right, kind, detail:d} of matches) {
      const box = add(region, "div");
      const other = left === group.id ? right : left;
      add(box, "strong", kind, "flag");
      add(box, "p", short(d.first) + " ↔ " + short(d.second) + " · " + d.shared +
        " shared windows · Period ratio " + fmt(d.period_ratio, 6), "sg-code");
      add(box, "p", "Maximum timing offset " + (d.max_offset_d == null ? "unknown" :
        fmt(d.max_offset_d * 1440, 2, " min")) + " · Tolerance " + fmt(d.tolerance_d * 1440, 2, " min"), "fine");
      button(box, "Inspect " + other + " →", () => choose(other), "sg-link").disabled = !!edit;
    }
  }

  function showDetection(parent, detection) {
    const tile = add(parent, "article", null, "sg-detection");
    const top = add(tile, "div", null, "flex");
    add(top, "strong", detection.algorithm, "sg-" + detection.algorithm);
    add(top, "span", sectorLabel(detection), "tag");
    const list = add(tile, "dl");
    pairs(list, [
      ["Period", fmt(detection.period_d, 8, " d")],
      ["Depth", fmt(detection.depth_percent, 4, "%")],
      ["Duration", fmt(detection.duration_h, 3, " h")],
      ["Sampled events", detection.events]
    ]);
    const meta = add(tile, "details");
    add(meta, "summary", "Detection " + short(detection.id));
    add(meta, "p", detection.id, "sg-code");
    add(meta, "p", "Epoch " + fmt(detection.epoch_bjd_tdb, 7, " BJD TDB"));
    add(meta, "p", "Curve · " + detection.curve, "sg-code");
    for (const flag of detection.flags) add(meta, "p", flag, "flag");
    for (const run of detection.runs) {
      const label = detection.runs.length === 1 ? "Review run" : "Review " + short(run);
      const a = add(tile, "a", label + " →");
      a.href = "#review/" + encodeURIComponent(run);
      a.setAttribute("aria-label", "Review " + caption(detection) + " · " + short(run));
    }
  }

  function editor(parent, group, signals, others) {
    const box = add(parent, "form", null, "sg-editor");
    const splitting = edit.action === "split";
    add(box, "h3", splitting ? "Split detections" : "Merge groups");
    add(box, "p", splitting ?
      "Choose detections to move. Leave at least one in this group." :
      "Keep " + group.id + ". Move all detections from a second group on this TIC into it.", "fine");
    if (splitting) {
      for (const d of group.detections) {
        const label = add(box, "label", null, "sg-choice");
        const check = add(label, "input");
        check.type = "checkbox";
        check.value = d.id;
        add(label, "span", caption(d) + " · " + short(d.id));
      }
    } else {
      const label = add(box, "label", "Group to retire");
      const select = add(label, "select");
      select.required = true;
      select.add(new Option("Choose a group", ""));
      for (const other of others) {
        select.add(new Option(other.id + " · " + count(other.detections.length), other.id));
      }
    }
    const label = add(box, "label", "Reason for the change");
    const reason = add(label, "textarea");
    reason.required = true;
    reason.maxLength = 1000;
    reason.placeholder = "Record the timing, shape or provenance evidence.";
    const pending = add(box, "p", "", "warning");
    pending.id = "sg-conflict";
    pending.setAttribute("role", "alert");
    const actions = add(box, "div", null, "sg-row");
    const save = add(actions, "button", splitting ? "Confirm split" : "Confirm merge", "main");
    save.id = "sg-save";
    save.type = "submit";
    const cancel = button(actions, "Cancel", () => {
      edit = null;
      message = "";
      draw();
    });
    cancel.id = "sg-cancel";
    add(box, "p", "Revision " + edit.revision + " · The reason stays in private, permanent history.", "fine");
    const selected = () => Array.from(box.querySelectorAll("input:checked"), el => el.value);
    box.oninput = () => {
      reason.setCustomValidity("");
      const count = selected().length;
      save.disabled = edit.busy || edit.stale || !reason.value.trim() ||
        (splitting ? !count || count >= group.detections.length : !box.querySelector("select").value);
    };
    box.oninput();
    box.onsubmit = async event => {
      event.preventDefault();
      if (!edit || edit.busy || edit.stale || save.disabled) return;
      const body = {group: group.id, revision: edit.revision, reason: reason.value.trim()};
      if (splitting) body.detections = selected();
      else body.retire = box.querySelector("select").value;
      const change = splitting ?
        "Move " + count(body.detections.length) + " out of " + group.id + "?" :
        "Move every detection from " + body.retire + " into " + group.id + "?";
      if (!window.confirm(change + "\n\nThe change and reason will be recorded permanently.")) return;
      edit.busy = true;
      for (const el of box.elements) el.disabled = true;
      let result;
      try {
        result = await post("/api/groups/" + edit.action, body);
      } catch {
        pending.textContent = "Change unverified. Copy your reason, cancel and check the latest history before retrying.";
        edit.stale = true;
        edit.busy = false;
        cancel.disabled = reason.disabled = false;
        await refresh();
        return;
      }
      active = result.group;
      message = "Change recorded · " + result.group;
      edit = null;
      drawn = "";
      pending.textContent = "Saved. Updating groups…";
      await refresh();
      // A periodic refresh already in flight can be superseded by the POST.
      if (snapshot.revision === body.revision) {
        setTimeout(() => { if (snapshot.revision === body.revision) refresh(); }, 750);
      }
    };
  }

  function draw() {
    const panel = empty($("signals-panel"));
    const signals = snapshot;
    const groups = signals.groups;
    if (!groups.length) {
      add(panel, "p", "No grouped control detections are available yet.", "card");
      return;
    }
    const group = groups.find(g => g.id === active) || groups[0];
    active = group.id;
    const grid = add(panel, "div", null, "sg-grid");
    const sidebar = add(grid, "aside", null, "card sg-sidebar");
    add(sidebar, "h2", "Review order · " + groups.length + " groups");
    add(sidebar, "p", "Priority reflects the need for inspection. It gives no probability of a planet.", "fine");
    for (const g of groups) {
      const item = button(sidebar, "", () => choose(g.id), "sg-item");
      item.disabled = !!edit;
      item.setAttribute("aria-pressed", String(g.id === group.id));
      const top = add(item, "span", null, "flex");
      add(top, "strong", "TIC " + g.tic);
      badge(top, g.priority);
      add(item, "span", g.id, "sg-code");
      add(item, "span", count(g.detections.length) + " · " + sectorLabel(g), "fine");
    }
    add(sidebar, "p", "Revision " + signals.revision, "fine");
    const pane = add(grid, "article", null, "card sg-pane");
    const top = add(pane, "div", null, "flex sg-heading");
    const title = add(top, "h2", "TIC " + group.tic);
    title.id = "sg-title";
    title.tabIndex = -1;
    badge(top, group.priority);
    add(pane, "p", group.id + (group.manual ? " · Manually reviewed" : ""), "sg-code");
    if (message) add(pane, "p", message, "good").setAttribute("role", "status");
    const reasons = add(pane, "div", null, "sg-row");
    for (const reason of group.reasons) add(reasons, "span", reason, "tag");
    const others = groups.filter(g => g.tic === group.tic && g.id !== group.id);
    showRelations(pane, group, signals);
    const evidence = add(pane, "div", null, "sg-evidence");
    for (const d of group.detections) showDetection(evidence, d);
    add(pane, "p", "Methods using the same observations share noise. Agreement alone cannot validate a planet.", "fine");
    if (edit) editor(pane, group, signals, others);
    else {
      const buttons = add(pane, "div", null, "sg-row");
      for (const action of ["split", "merge"]) {
        const split = action === "split";
        const b = button(buttons, split ? "Split detections" : "Merge groups", () => {
          edit = {action, revision:signals.revision, stale:false, busy:false};
          message = "";
          draw();
          $("signals-panel").querySelector(".sg-editor input,.sg-editor select").focus();
        });
        b.id = "sg-" + action;
        b.disabled = split ? group.detections.length < 2 : !others.length;
        if (b.disabled) b.title = split ? "Requires two or more detections" : "Requires two groups on this TIC";
      }
    }
    showHistory(pane, signals);
  }

  return current => {
    const next = current.signals;
    if (!next) {
      drawn = "";
      if (!edit) add(empty($("signals-panel")), "p", "Signal grouping unavailable.", "card");
      else {
        edit.stale = true;
        text("sg-conflict", "Grouping unavailable. Copy your reason before canceling.");
        $("sg-save").disabled = true;
      }
      return;
    }
    snapshot = next;
    if (edit) {
      if (next.revision !== edit.revision && !edit.busy) {
        edit.stale = true;
        text("sg-conflict", "Membership changed while editing. Copy your reason and cancel to inspect the latest groups.");
        $("sg-save").disabled = true;
      }
      return;
    }
    const key = JSON.stringify(next);
    if (key === drawn) return;
    drawn = key;
    draw();
  };
})();
