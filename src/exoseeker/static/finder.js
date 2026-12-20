"use strict";

document.addEventListener("DOMContentLoaded", () => {
  const trigger = $("find-run");
  if (!/Mac|iPhone|iPad/.test(navigator.platform)) trigger.querySelector("kbd").textContent = "Ctrl K";
  const dialog = add(document.body, "dialog");
  dialog.id = "finder";
  dialog.setAttribute("aria-label", "Quick switcher");
  trigger.setAttribute("aria-haspopup", "dialog");
  trigger.setAttribute("aria-controls", dialog.id);
  trigger.setAttribute("aria-keyshortcuts", "Control+K Meta+K");

  const bar = add(dialog, "div", null, "finder-bar");
  icon(bar, "lens");
  const input = add(bar, "input");
  input.id = "finder-input";
  input.placeholder = "View, target, TIC or sector";
  input.autofocus = true;
  input.autocomplete = "off";
  input.spellcheck = false;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-label", "Find a view, target, TIC or sector");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "true");
  const close = add(bar, "button", "Esc");
  close.id = "finder-close";
  close.setAttribute("aria-label", "Close quick switcher");
  close.onclick = () => dialog.close();

  const results = add(dialog, "div");
  results.id = "finder-results";
  results.setAttribute("role", "listbox");
  results.setAttribute("aria-label", "Destinations");
  input.setAttribute("aria-controls", results.id);
  const foot = add(dialog, "div", null, "finder-foot");
  const status = add(foot, "span");
  status.setAttribute("role", "status");
  const keys = add(foot, "span");
  keys.setAttribute("aria-hidden", "true");
  add(keys, "kbd", "↑ ↓");
  keys.append("Move");
  add(keys, "kbd", "Enter");
  keys.append("Open");

  let options = [], active = 0;
  const compact = value => value.toLowerCase().replace(/[\s,.+\-–—]/g, "");
  function matches(item, terms) {
    const fields = [compact(item.name)];
    if (item.route) fields.push(item.route);
    if (item.run) {
      fields.push("tic" + item.run.tic, ...item.run.sectors.map(String));
    }
    return terms.every(term => {
      // A search for S2 must not select Sector 29 or a TIC containing "2".
      if (/^s\d+$/.test(term)) return item.run?.sectors.includes(Number(term.slice(1)));
      return fields.some(value => value.includes(term));
    });
  }

  function go(item) {
    dialog.close();
    if (item.route) location.hash = item.route;
    else if (view === "overview" || view === "review") inspectRun(item.run.id);
    else location.hash = "review/" + item.run.id;
  }

  function highlight(index) {
    options[active]?.row.setAttribute("aria-selected", "false");
    active = index;
    const row = options[active]?.row;
    if (!row) return;
    row.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", row.id);
    if (index === 0) results.scrollTop = 0;
    else row.scrollIntoView({block: "nearest"});
  }

  function filter() {
    const terms = input.value.toLowerCase()
      .replace(/\b(?:sectors?|s)\s*(\d+(?:\s*\+\s*\d+)*)\b/g,
        (_, numbers) => "s" + numbers.replace(/\s*\+\s*/g, " s"))
      .split(/\s+/).map(compact).filter(Boolean);
    empty(results);
    input.removeAttribute("aria-activedescendant");
    options = [];
    function group(label, items) {
      const rows = items.filter(item => matches(item, terms));
      if (!rows.length) return;
      const section = add(results, "div");
      section.setAttribute("role", "group");
      section.setAttribute("aria-label", label);
      add(section, "div", label, "finder-label").setAttribute("aria-hidden", "true");
      for (const item of rows) {
        const row = add(section, "div");
        row.id = "finder-option-" + options.length;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", "false");
        const glyph = item.route && document.querySelector('nav [data-view="' + item.route + '"] svg');
        if (glyph) row.append(glyph.cloneNode(true));
        else icon(row, "stars");
        const title = add(row, "span", item.name);
        if (item.run) {
          if (!item.name.includes(String(item.run.tic))) add(title, "small", "TIC " + item.run.tic);
          add(row, "span", sectorLabel(item.run), "finder-sector");
        }
        row.onclick = () => go(item);
        options.push({row, item});
      }
    }
    group("Workspaces", Object.entries(pages).map(([route, name]) => ({route, name})));
    group("Control reports", (data?.reports || []).map(run => ({run, name: run.reference.name})));
    highlight(0);
    const count = options.length;
    keys.hidden = !count;
    status.textContent = count ? pretty(count) + (count === 1 ? " result" : " results")
      : data ? "No matches. Try a TIC or sector." : "No matching views. Reports are unavailable.";
  }

  function open() {
    if (dialog.open) {
      input.focus();
      input.select();
      return;
    }
    if (document.querySelector("dialog[open]")) return;
    input.value = "";
    filter();
    dialog.showModal();
  }

  trigger.onclick = open;
  input.oninput = filter;
  document.addEventListener("keydown", event => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey &&
        event.key.toLowerCase() === "k" && !event.isComposing) {
      event.preventDefault();
      open();
    }
  });
  dialog.onkeydown = event => {
    // Let the dialog handle Escape without also resetting a zoomed chart.
    if (event.key === "Escape") event.stopPropagation();
    if (event.target !== input || event.isComposing || !options.length) return;
    if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      event.preventDefault();
      const step = event.key === "ArrowUp" ? -1 : 1;
      highlight((active + step + options.length) % options.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(options[active].item);
    }
  };
  dialog.onclose = () => {
    // Native focus restoration can miss a control redrawn by a status update.
    if (document.activeElement === document.body) trigger.focus({preventScroll: true});
  };
  // The first status response can arrive while the user is already typing.
  const observer = new MutationObserver(() => {
    if (dialog.open && data) filter();
    if (data) observer.disconnect();
  });
  if (!data) observer.observe($("stamp"), {childList: true});
});
