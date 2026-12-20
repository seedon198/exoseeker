"use strict";

const $ = id => document.getElementById(id);
const text = (id, value) => { $(id).textContent = value; };
const empty = parent => { parent.replaceChildren(); return parent; };
const pretty = value => Number.isFinite(value) ? value.toLocaleString("en-US") : "—";
const fmt = (value, places, suffix = "") => Number.isFinite(value) ? value.toFixed(places) + suffix : "—";
const when = seconds => Number(seconds) > 0
  ? new Date(Number(seconds) * 1000).toISOString().slice(0, 19).replace("T", " ") : "—";
const sectorLabel = run => (run.sectors.length > 1 ? "Sectors " : "Sector ") + run.sectors.join(" + ");
const runLabel = run => run.reference.name + "  ·  " + sectorLabel(run);
const labels = {
  unreviewed: "Unreviewed", shortlisted: "Shortlisted", rejected: "Rejected",
  ambiguous: "Ambiguous", follow_up: "Follow-up", note: "Add note"
};
const pages = {overview: "Validation overview", signals: "Control signals", review: "Run review", campaigns: "Research campaigns", studies: "Validation studies", submissions: "Scientific submission centre", system: "System status"};
if (!/Mac|iPad|iPhone/.test(navigator.platform)) {
  $("find-run").querySelector("kbd").textContent = "Ctrl K";
}
const pageSize = 10;
let data = null;
let selected = null;
let view = "overview";
let page = 0;
let sort = 0;
let direction = -1;
let busy = false;
let changes = 0;
let systemPending = false;
let latestChecks = "";
const drafts = new Map();

function add(parent, tag, value, cls) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = String(value);
  if (cls) node.className = cls;
  parent.append(node);
  return node;
}

function icon(parent, name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  parent.append(svg);
}

function pairs(dl, fields) {
  empty(dl);
  for (const [label, value] of fields) {
    const line = add(dl, "div");
    add(line, "dt", label);
    add(line, "dd", value ?? "—");
  }
}

function statusBadge(parent, run, compact = false) {
  const options = {
    "known planet control recovered": ["Known planet recovered", "Recovered", "good"],
    "exclude catalogued EB control": ["Eclipsing binary excluded", "EB excluded", "flag"],
    "planet control missed": ["Planet control missed", "Missed", "flag"],
    "EB match unresolved": ["Binary match unresolved", "Unresolved", "flag"]
  };
  const opts = options[run.outcome] || [run.outcome, run.outcome, ""];
  add(parent, "span", opts[compact ? 1 : 0], "badge " + opts[2]);
}

function metrics(d) {
  const jobs = d.jobs;
  const values = view === "system" ? [
    ["pulse", d.workers, "Active workers"],
    ["layers", (jobs.queued || 0) + (jobs.retry_pending || 0), "Waiting jobs"],
    ["done", d.completed_last_hour, "Jobs in last hour"],
    ["journal", (jobs.failed || 0) + (jobs.quarantined || 0), "Failed or quarantined"]
  ] : [
    ["stars", d.stars, "Stars searched"],
    ["layers", d.observations, "Observations"],
    ["done", jobs.completed || 0, "Jobs completed"],
    ["journal", d.reports.filter(r => r.review === "unreviewed" && r.state === "completed").length, "Awaiting review"]
  ];
  const links = {
    stars: ["Find a target", () => $("find-run").click()],
    layers: ["View runs by observation", () => openRuns("")],
    done: ["Check the worker and job queue", () => { location.hash = "system"; }],
    journal: ["Filter runs awaiting review", () => openRuns("unreviewed")]
  };
  for (const [glyph, count, label] of values) {
    const action = view === "overview" && links[glyph];
    const cell = add($("metrics"), action ? "button" : "div", null, "kpi");
    icon(add(cell, "span", null, "glyph"), glyph);
    const info = add(cell, "span");
    add(info, "span", label, "kpi-label");
    add(info, "strong", pretty(count));
    if (action) {
      cell.title = action[0];
      cell.setAttribute("aria-label", label + " " + pretty(count) + ". " + action[0]);
      cell.onclick = action[1];
      icon(cell, "up-right");
    }
  }
}

function openRuns(filter) {
  $("query").value = "";
  $("filter").value = filter;
  page = 0;
  renderTable();
  $("runs-panel").scrollIntoView({block:"start"});
  $(filter ? "filter" : "query").focus({preventScroll:true});
}

function signalSummary(r) {
  const s = r.signal;
  statusBadge(empty($("classification")), r);
  if (r.catalog?.status) {
    const conflict = /conflict|incomplete|ambiguous/i.test(r.catalog.status);
    add($("classification"),"p",r.catalog.status, conflict ? "catalog flag" : "catalog subtle");
  }
  pairs($("signal-values"), [
    ["BLS period", fmt(s.period_d, 8, " d")],
    ["Transit depth", fmt(s.depth_percent, 4, "%")],
    ["Box duration", fmt(s.duration_h, 2, " h")],
    ["Sampled events", pretty(s.sampled_events.length)],
    ["Baseline", fmt(s.baseline_d, 2, " d")],
    ["White-noise SNR", fmt(s.white_noise_snr, 1)]
  ]);
  $("review-link").href = "#review/" + r.id;
  $("review-link").firstChild.textContent = view === "review" ? "Add review " : "Review run ";
  $("review-link").onclick = event => {
    if (view !== "review") return;
    event.preventDefault();
    $("details").scrollIntoView({block:"start"});
    $("action").focus({preventScroll:true});
  };
  $("submission-link").hidden = r.state !== "completed";
  $("submission-link").href = "#submissions/" + r.id;
  $("download-link").hidden = r.state !== "completed";
  $("download-link").href = "/reports/" + encodeURIComponent(r.id);
}

// Median lost light, computed only from the verified in-aperture pixels.
function apertureView(parent, record) {
  const d = record.aperture;
  const mask = d.aperture;
  const median = series => {
    const a = [...series].sort((a,b) => a-b);
    return (a[Math.floor((a.length-1)/2)] + a[Math.floor(a.length/2)]) / 2;
  };
  add(parent, "h3", "Sector 2 · eclipse diagnostics");
  const groups = [true,false].map(primary => d.events.filter(e => Number.isInteger(e.cycle) === primary));
  const rows = groups.map((g,i) => [
    i ? "Secondary SAP depth" : "Primary SAP depth",
    g.length ? fmt(100*median(g.map(e => e.depth)),3,"%") + " · " + g.length + " events" : "Unavailable"
  ]);
  rows.push(["SPOC aperture", mask.flat().filter(Boolean).length+" pixels"]);
  pairs(add(parent,"dl"),rows);
  if (d.tpf_sha256 && groups.every(g => g.length)) {
    const images = groups.map(g => mask.map((row,y) =>
      row.map((used,x) => used ? median(g.map(e => e.image_e_per_s[y][x])) : null)));
    const scale = Math.max(1,...images.flat(2).filter(Number.isFinite).map(Math.abs));
    const holder=add(parent,"div",null,"difference-images");
    for (const [idx,img] of images.entries()) {
      const title=idx ? "Secondary" : "Primary";
      const figure=add(holder,"div");
      const map=add(figure,"canvas");
      map.width=img[0].length*42;
      map.height=img.length*42;
      map.setAttribute("aria-label",title+" eclipse. Median flux deficit inside the SPOC aperture.");
      const pen=map.getContext("2d");
      pen.fillStyle="#080f19";
      pen.fillRect(0,0,map.width,map.height);
      img.forEach((row,y) => row.forEach((v,x) => {
        const cell=42*(img.length-1-y);
        pen.fillStyle=v==null ? "#131f2e" : (v<0 ? "#60bef2" : "#ffba54");
        pen.globalAlpha=v==null ? 1 : .12+.88*Math.min(1,Math.abs(v)/scale);
        pen.fillRect(42*x+1,cell+1,40,40);
      }));
      pen.globalAlpha=1;
      for (const star of d.gaia_positions) {
        const [x,y]=star.xy;
        const target=star.source_id===record.gaia?.target_source_id;
        pen.beginPath();
        pen.arc((x+.5)*42,(img.length-y-.5)*42,target ? 11 : 6,0,Math.PI*2);
        pen.lineWidth=5; pen.strokeStyle="#081318"; pen.stroke();
        pen.lineWidth=3; pen.strokeStyle=target ? "#59ffd6" : "#ffffff"; pen.stroke();
      }
      add(figure,"p", title+" · "+groups[idx].length+" events","fine");
    }
    add(parent,"p","Median out-of-eclipse minus in-eclipse flux. Amber marks deficits and blue marks increases. Shared linear scale to ±"+fmt(scale,1," e⁻/s")+". Only aperture pixels were measured. Rings show Gaia positions, with the provisional host in green.","fine");
  }
  add(parent,"p",d.limitation,"fine");
}

function followupPanel(r) {
  const pane=$("requested");
  const a=r.sensitivity;
  const state=JSON.stringify([r.id,r.state,a?.state,a?.sha256,data.catalog_pending]);
  if(pane.dataset.key===state) return;
  pane.dataset.key=state;
  empty(pane);
  text("request-feedback","");
  if(r.state!=="completed") {
    add(pane,"p","Requests become available after the original report completes.","fine");
    return;
  }
  const controls=add(pane,"div",null,"request-buttons");
  function request(kind,label,disabled) {
    const b=add(controls,"button",label);
    b.id="request-"+kind;
    b.disabled=disabled;
    b.onclick=async()=>{
      b.disabled=true;
      try {
        await post("/api/runs/"+r.id+"/request/"+kind);
        await refresh();
      } catch {
        if(selected?.id===r.id) text("request-feedback","Could not verify this request. Refresh to check the queue.");
        b.disabled=false;
      }
    };
  }
  request("sensitivity",a ? "Detrending · "+a.state : "Compare detrending",Boolean(a));
  request("catalog",data.catalog_pending?"Catalog check queued":"Recheck catalogs",data.catalog_pending);
  add(pane,"p","Compare the original 0.75-day median with a 1.25-day window. A catalog request queues one shared refresh for all controls, subject to a one-hour cooldown.","fine");
  if(a?.state==="integrity failure") add(pane,"p","Checkpoint verification failed. Inspect the store before using this measurement.","flag");
  if(!a?.report) return;
  const s=a.report.signal;
  const alt=add(pane,"dl");
  pairs(alt,[
    ["Alternate period",fmt(s.period_d,8," d")],
    ["Depth · original",fmt(r.signal.depth_percent,4,"%")],
    ["Depth · alternate",fmt(s.depth_percent,4,"%")],
    ["Relative depth change",fmt(100*(s.depth_percent/r.signal.depth_percent-1),2,"%")],
    ["Control comparison",a.report.outcome]
  ]);
  add(pane,"p","Both measurements use the same observations. The evidence ZIP contains the alternate result and its provenance.","fine");
}

function details(r) {
  const {signal: s, reference: ref, catalog, host, diagnostics: diag, tls, gaia} = r;
  const key = JSON.stringify([r.id, catalog, diag, tls, host, gaia, r.fit?.digest, r.aperture?.digest]);
  if (key === latestChecks) return;
  latestChecks = key;
  const box = empty($("checks"));
  const section = (name, fields) => {
    add(box, "h3", name);
    pairs(add(box, "dl"), fields);
  };
  section("Reference comparison", [
    ["Control", ref.name],
    ["Reference period", fmt(ref.period_d, 8, " d")],
    ["Nearest period ratio", fmt(r.nearest_period_ratio, 2, "×")],
    ["Epoch (BJD TDB)", fmt(s.epoch_bjd_tdb, 7)],
    ["Epoch residual at reference period", fmt(r.residuals.epoch_minutes, 2, " min")],
    ["Reference width", fmt(ref.duration_h, 3, " h")],
    ["Reference depth", fmt(ref.depth_percent, 4, "%")]
  ]);
  const citation = add(box, "a", ref.snapshot + " ↗");
  if (/^https:\/\/(ui\.adsabs\.harvard\.edu|archive\.stsci\.edu)\//.test(ref.source)) {
    citation.href = ref.source;
    citation.target = "_blank";
    citation.rel = "noopener noreferrer";
  }
  section("Vetting", [
    ["Odd / even depth", s.odd_even_secondary_percent.slice(0, 2).map(n => fmt(n, 4, "%")).join(" / ")],
    ["Half-phase depth", fmt(s.odd_even_secondary_percent[2], 4, "%")],
    ["Formal depth error", fmt(s.formal_depth_error_percent, 5, "%")],
    ["Flags", s.flags.join(", ") || "None recorded"]
  ]);
  add(box, "h3", "Transit Least Squares");
  if (tls) {
    pairs(add(box, "dl"), [
      ["TLS period", fmt(tls.period_d, 8, " d")],
      ["TLS duration", fmt(tls.duration_h, 2, " h")],
      ["TLS depth", fmt(tls.depth_percent, 4, "%")],
      ["TLS SDE", fmt(tls.sde, 2)],
      ["Agreement", typeof tls.agreement === "boolean" ? (tls.agreement ? "Yes" : "No") : tls.agreement]
    ]);
    for (const warning of tls.warnings || []) add(box, "p", warning, "flag");
  } else add(box, "p", "No TLS comparison recorded.", "fine");
  if (r.fit) {
    const fit = r.fit.signal, bs = r.fit.bootstrap;
    const interval = k => (bs.percentiles[k] || []).map(v => fmt(v, 5)).join(" / ");
    section("Transit model · BATMAN", [
      ["Fitted period", fmt(fit.period_d, 8, " d")],
      ["Radius ratio", fmt(fit.radius_ratio, 5)],
      ["Duration", fmt(fit.duration_h, 3, " h")],
      ["Radius ratio · 16 / 50 / 84%", interval("radius_ratio")],
      ["Event bootstrap fits", bs.accepted + " / " + bs.requested]
    ]);
    add(box, "p", "Conditional fit. Bootstrap percentiles exclude stellar and model systematics.", "fine");
    const details = add(box, "details");
    add(details, "summary", "Fit assumptions and limitations");
    for (const note of r.fit.limitations) add(details, "p", note, "fine");
  }
  add(box, "h3", "Catalog cross-checks");
  if (catalog) {
    pairs(add(box, "dl"), [
      ["Assessment", catalog.status], ["Novelty", catalog.novelty], ["Checked", when(catalog.checked)]
    ]);
    for (const c of catalog.checks) {
      const group = add(box, "details");
      const matches = c.matches || [];
      const overlaps = matches.filter(m => /overlap/i.test(m.assessment)).length;
      add(group, "summary", c.source + " · " + (c.error ? "Unavailable" : overlaps + " overlaps"));
      if (c.snapshot) add(group, "p", c.snapshot, "fine");
      if (c.error) add(group, "p", c.error, "flag");
      for (const m of matches) {
        const vals = [m.name, m.disposition, fmt(m.period_d, 7, " d"), m.assessment];
        if (m.windows != null) vals.push(m.overlap + "/" + m.windows + " windows");
        add(group, "p", vals.filter(Boolean).join(" · "));
      }
      if (!c.error && !matches.length) add(group, "p", "No matches reported. Novelty remains unverified.");
    }
  } else add(box, "p", "Catalog verification incomplete. Novelty is not established.", "fine");
  add(box, "h3", "Coverage and centroids");
  if (diag) {
    pairs(add(box, "dl"), [
      ["Supported windows", diag.supported + " of " + diag.windows],
      ["Central samples", diag.central_points + " of " + diag.in_box_points + " in box"],
      ...(diag.centroids || []).map(c => [
        "Sector " + c.sector + " · Δx, Δy",
        fmt(c.dx_millipixel, 2) + ", " + fmt(c.dy_millipixel, 2) + " mpix · " + c.n_events + " events"
      ])
    ]);
    add(box, "p", "Exploratory centroid offsets in millipixels cannot rule out contamination.", "fine");
  } else add(box, "p", "No coverage or centroid diagnostics recorded.", "fine");
  if (r.aperture) apertureView(box,r);
  add(box, "h3", "Gaia DR3 neighbors");
  if (gaia?.neighbors) {
    const closest = gaia.neighbors.slice(0, 5);
    const hostId = gaia.target_source_id || "Unresolved";
    pairs(add(box, "dl"), [
      ["Provisional host", hostId],
      ["Sources within " + fmt(gaia.radius_arcsec, 0, "″"), pretty(gaia.neighbors.length)]
    ]);
    if (closest.length) {
      add(box, "p", "Nearest sources by separation from " + gaia.center, "fine");
      const table = add(add(box, "div", null, "overflow"), "table");
      const head = add(add(table, "thead"), "tr");
      for (const label of ["Gaia DR3 ID", "Separation", "G (mag)", "Epoch"]) add(head, "th", label);
      const body = add(table, "tbody");
      for (const star of closest) {
        const row = add(body, "tr");
        add(row, "td", star.source_id);
        add(row, "td", fmt(star.separation_arcsec,2,"″"));
        add(row, "td", fmt(star.phot_g_mean_mag,2));
        add(row, "td", fmt(star.propagated ? gaia.epoch_jyear : star.ref_epoch, 2));
      }
    }
    add(box, "p", "Sector 2 midpoint only. Sources without proper motion retain their reference epoch. Gaia magnitudes differ from TESS flux. Contamination remains unresolved.", "fine");
  } else add(box, "p", "No neighbor measurements recorded. Contamination remains unresolved.", "fine");
  const source = add(box, "details");
  add(source, "summary", "Host and processing information");
  pairs(add(source, "dl"), [
    ["TIC", r.tic], ["RA (degrees)", fmt(host?.RA_OBJ, 6)], ["Dec (degrees)", fmt(host?.DEC_OBJ, 6)],
    ["Temperature", fmt(host?.TEFF, 0, " K")], ["Radius", fmt(host?.RADIUS, 3, " R☉")],
    ["TESS magnitude", fmt(host?.TESSMAG, 3)], ["Crowding, sector " + (host?.SECTOR ?? "—"), fmt(host?.CROWDSAP, 4)],
    ["Run created", when(r.created)], ["Run ID", r.id], ["Samples", pretty(s.points)],
    ["Method", "SPOC PDCSAP · median detrending · BLS"]
  ]);
}

function reviewState(r) {
  text("review-state", labels[r.review] || "Unreviewed");
  const feed = empty($("history"));
  const history = [...(r.history || [])].sort((a,b) => b.created - a.created);
  for (const item of history) {
    const entry = add(feed, "li");
    add(entry, "time", when(item.created));
    add(entry, "strong", item.action === "note" ? "Note" : labels[item.action]);
    if (item.note) add(entry, "p", item.note);
  }
  if (!history.length) add(feed, "li", "No reviews yet.", "subtle");
  $("save-review").disabled = r.state !== "completed" || busy;
}

function showDraft(r) {
  const draft = drafts.get(r.id);
  $("note").value = draft?.note || "";
  $("action").value = draft?.action || "note";
  text("saved", "");
  requireNote();
}

function requireNote() {
  $("note").required = ["rejected", "note"].includes($("action").value);
  $("note").setCustomValidity("");
  document.querySelector("label[for=note]").textContent = $("note").required ? "Note or reason (required)" : "Note or reason (optional)";
}

const columns = [
  ["Target", r => r.reference.name],
  ["Sectors", r => r.sectors.join(", ")],
  ["Period (d)", r => r.signal.period_d],
  ["Depth (%)", r => r.signal.depth_percent],
  ["Events", r => r.signal.sampled_events.length],
  ["Comparison", r => r.outcome],
  ["Review", r => labels[r.review]],
  ["Created (UTC)", r => r.created]
];

function setupTable() {
  for (const [i, column] of columns.entries()) {
    $("sort-field").add(new Option("Sort · "+column[0], i));
    const head = add($("sorters"), "th");
    head.scope = "col";
    const btn = add(head, "button", column[0]);
    btn.onclick = () => {
      direction = sort === i ? -direction : 1;
      sort = i;
      page = 0;
      renderTable();
    };
  }
  $("sort-field").onchange = () => {
    sort = $("sort-field").selectedIndex;
    page = 0;
    renderTable();
  };
  $("sort-order").onclick = () => {
    direction *= -1;
    page = 0;
    renderTable();
  };
  const actionCol = add($("sorters"), "th");
  actionCol.setAttribute("aria-label", "Open review");
  sort = columns.length - 1;
  for (const [value, name] of Object.entries(labels)) {
    if (value !== "note") $("filter").add(new Option(name, value));
    $("action").add(new Option(name, value));
  }
  for (const id of ["filter", "query"]) {
    $(id).oninput = () => { page = 0; renderTable(); };
  }
  $("prev").onclick = () => { page--; renderTable(); };
  $("next").onclick = () => { page++; renderTable(); };
}

function renderTable() {
  const needle = $("query").value.trim().toLowerCase();
  const filter = $("filter").value;
  const list = data.reports.filter(r => (!filter || r.review === filter) &&
    [r.id, r.tic && "TIC " + r.tic, r.reference.name, sectorLabel(r)].join(" ").toLowerCase().includes(needle));
  text("count", list.length);
  $("sort-field").selectedIndex = sort;
  $("sort-order").title = direction > 0 ? "Ascending · reverse order" : "Descending · reverse order";
  $("sort-order").setAttribute("aria-label",$("sort-order").title);
  text("sort-order",direction > 0 ? "↑" : "↓");
  for (const [i, col] of columns.entries()) {
    const th = $("sorters").children[i];
    th.setAttribute("aria-sort", i !== sort ? "none" : direction > 0 ? "ascending" : "descending");
    th.firstChild.textContent = col[0] + (i === sort ? (direction > 0 ? " ↑" : " ↓") : "");
  }
  const value = columns[sort][1];
  list.sort((a,b) => direction * (typeof value(a) === "number" ? value(a) - value(b) : String(value(a)).localeCompare(value(b), "en", {numeric:true})));
  const total = Math.ceil(list.length / pageSize);
  page = Math.max(0, Math.min(total - 1, page));
  const focused = document.activeElement;
  const lastKey = focused?.closest("#runs tr[data-key]")?.dataset.key;
  const body = empty($("runs"));
  for (const r of list.slice(page * pageSize, (page + 1) * pageSize)) {
    const row = add(body, "tr", null, r.id === selected?.id ? "selected" : "");
    row.dataset.key = r.id;
    const target = add(add(row, "td"), "button", r.reference.name);
    target.setAttribute("aria-label", "Inspect " + runLabel(r));
    target.title = "TIC " + r.tic + " · " + r.id;
    add(row, "td", r.sectors.join(" + "));
    add(row, "td", fmt(r.signal.period_d, 7));
    add(row, "td", fmt(r.signal.depth_percent, 4));
    add(row, "td", r.signal.sampled_events.length);
    statusBadge(add(row, "td"), r, true);
    add(row, "td", labels[r.review] || "Unreviewed");
    add(row, "td", when(r.created).slice(0,16));
    const review = add(add(row, "td"), "a", "Review");
    review.href = "#review/" + r.id;
    icon(review, "arrow");
    if (r.id === lastKey) (focused.tagName === "A" ? review : target).focus({preventScroll:true});
    for (const [index, [name]] of columns.entries()) row.children[index].dataset.label = name;
    review.setAttribute("aria-label", "Review " + runLabel(r));
    row.onclick = event => {
      if (event.target.closest("a") || window.getSelection()?.toString()) return;
      inspectRun(r.id);
    };
  }
  if (!list.length) {
    const cell = add(add(body, "tr"), "td", data.reports.length ? "No matching runs. Try a different search or filter." : "No validation results yet. Run exoseeker validate to process the pinned controls.", "empty");
    cell.colSpan = columns.length + 1;
  }
  $("pages").hidden = total <= 1;
  text("page", (page + 1) + " / " + total);
  $("prev").disabled = page === 0;
  $("next").disabled = page + 1 >= total;
}

function simpleTable(id, columns, rows, message) {
  const parent = empty($(id));
  if (!rows.length) { add(parent, "p", message); return; }
  const table = add(parent, "table");
  const header = add(add(table, "thead"), "tr");
  for (const label of columns) add(header, "th", label);
  const body = add(table, "tbody");
  for (const cells of rows) {
    const row = add(body, "tr");
    for (const value of cells) add(row, "td", value ?? "—");
  }
}

function system(d) {
  renderHealth(d.monitoring);
  const q = d.jobs;
  pairs($("queue"), [
    ["Worker status", d.worker], ["Active jobs", q.running || 0],
    ["Queued", q.queued || 0], ["Retry pending", q.retry_pending || 0],
    ["Failed", q.failed || 0], ["Quarantined", q.quarantined || 0],
    ["Completed", q.completed || 0], ["Latest checkpoint", when(d.last_checkpoint)]
  ]);
  text("toggle-worker", d.paused ? "Resume worker" : "Pause worker");
  $("toggle-worker").disabled = systemPending;
  text("worker-feedback", d.paused ? "Pause requested. Work stops between stages." : "Pausing also stops the calibration study at a checkpoint.");
  const panel = empty($("resources"));
  for (const [label, number] of [["CPU", d.cpu_percent], ["Memory", d.memory_percent], ["Disk", d.disk_percent]]) {
    const row = add(panel, "div", null, "resource");
    add(row, "span", label);
    const bar = add(row, "progress");
    bar.max = 100;
    if (Number.isFinite(number)) bar.value = number;
    bar.setAttribute("aria-label", label);
    add(row, "span", fmt(number, 1, "%"));
  }
  pairs($("service"), [
    ["Free disk space", fmt(d.disk_free_gib, 1, " GiB")],
    ["Latest archive check", when(d.last_sync)], ["Latest backup", when(d.last_backup)],
    ["Pipeline version", d.version], ["AI API requests", d.ai_requests]
  ]);
  const b=d.backups;
  const atCap=b.cap>0 && b.count>=b.cap;
  $("request-backup").disabled= !b.cap || !d.workers || b.pending || atCap;
  const backupStatus = !b.cap ? "No scheduled backup directory" :
    (b.count+" of "+b.cap+" snapshots · "+
     (atCap ? "Archive copies before the next backup" :
     b.failures ? "Previous backup failed. Next retry after "+when(b.retry) :
     b.pending ? "Queued for the worker" : "Scheduled daily"));
  text("backup-state",backupStatus);
  $("backup-state").classList.toggle("flag",atCap || b.failures>0);
  simpleTable("archive", ["TIC", "Last success", "Next check due", "Failures", "Error"],
    d.archive.map(r => [r.tic, when(r.success), when(r.due), r.failures, r.error]), "No archive checks recorded.");
  simpleTable("jobs", ["TIC", "Stage", "State", "Updated", "Job ID", "Error"],
    d.active.map(r => [r.tic, r.stage, r.state, when(r.updated), r.id.slice(0,12), r.error]), "No unfinished jobs.");
  for (const [i,row] of Array.from($("jobs").querySelectorAll("tbody tr")).entries()) {
    const job=d.active[i];
    if (["failed","quarantined"].includes(job.state)) {
      const button=add(row.lastChild,"button","Retry");
      button.onclick=async()=>{
        if(!confirm("Retry this "+job.stage+" stage for TIC "+job.tic+"?")) return;
        button.disabled=true;
        try {await post("/api/jobs/"+job.id+"/retry"); await refresh();}
        catch {text("worker-feedback","Job state changed. Refresh to check.");button.disabled=false;}
      };
    }
  }
  const feed = empty($("system-events"));
  for (const event of d.events) {
    const row = add(feed, "li");
    add(row, "time", when(event.time));
    add(row, "strong", event.action);
    add(row, "p", event.detail);
  }
  if (!d.events.length) add(feed, "li", "No events recorded.", "subtle");
}

// Only the selected run's verified arrays are retained by the browser.
let plot = null;
let plotRequest = null;
let pendingPlotId = null;
let mode = "folded";
let range = null;
let coordinates = null;
let drag = null;
const chart = $("chart");
const context = chart.getContext("2d");
const color = name => getComputedStyle(document.documentElement).getPropertyValue("--" + name).trim();

async function loadPlot(r) {
  plotRequest?.abort();
  plotRequest = new AbortController();
  pendingPlotId = r.id;
  const signal = plotRequest.signal;
  plot = null;
  range = null;
  coordinates = null;
  $("plot-save").disabled = true;
  $("event-strip").hidden = true;
  $("reticle").hidden = true;
  $("marquee").hidden = true;
  drag = null;
  $("zoom-reset").disabled = true;
  text("plot-message", "Loading observations…");
  $("tooltip").hidden = true;
  $("event").hidden = true;
  $("zoom-tip").hidden = true;
  context.clearRect(0,0,chart.width,chart.height);
  empty($("legend"));
  empty($("event"));
  r.signal.sampled_events.forEach((e,i) => $("event").add(new Option("Event " + (i+1) + " · " + fmt(e.btjd,4), i)));
  try {
    const res = await fetch("/api/runs/" + encodeURIComponent(r.id) + "/plot", {signal});
    if (!res.ok) throw Error();
    const payload = await res.json();
    if (signal.aborted || selected?.id !== r.id) return;
    plot = payload;
    prepareEvents(r);
    draw();
  } catch {
    if (!signal.aborted) text("plot-message", "Plot unavailable. Check the worker and refresh.");
  } finally {
    if (!signal.aborted) pendingPlotId = null;
  }
}

// The rail is a time axis, not a uniformly spaced count. Show gaps
// between predicted centers and encode the local sample count in height.
const rail = $("event-rail");
let positions = [];
function prepareEvents(run) {
  const events = run.signal.sampled_events;
  empty(rail);
  $("event-preview").hidden = true;
  positions = [];
  $("event-strip").hidden = !events.length;
  if (!events.length) return;
  const start = events[0].btjd;
  const span = events.at(-1).btjd - start;
  const max = Math.max(1,...events.map(e=>e.points));
  for (const [i,e] of events.entries()) {
    const x = span ? (e.btjd-start)/span : .5;
    positions.push(x);
    const tick = add(rail,"span");
    tick.style.left = (100*x)+"%";
    tick.style.height = (4+16*e.points/max)+"px";

    tick.setAttribute("aria-hidden","true");
  }
  rail.setAttribute("aria-valuemax",events.length);
}
function eventDescription(i) {
  const events = selected.signal.sampled_events;
  const e = events[i];
  return "Event "+(i+1)+" of "+events.length+" · "+fmt(e.btjd,5)+" BTJD · "+pretty(e.points)+" samples";
}
function markEvent() {
  if (!positions.length) return;
  const i = $("event").selectedIndex;
  const inspecting = mode==="event";
  const active = rail.querySelector(".current");
  if (active) active.classList.remove("current");
  if (inspecting) rail.children[i].classList.add("current");
  rail.setAttribute("aria-valuenow",i+1);
  rail.setAttribute("aria-valuetext",eventDescription(i));
  text("event-number",inspecting ? (i+1)+" / "+positions.length : pretty(positions.length));
  $("event-prev").disabled = inspecting && i===0;
  $("event-next").disabled = inspecting && i===positions.length-1;
}
function inspectEvent(i) {
  if (!plot || !positions.length) return;
  $("event-preview").hidden = true;
  $("event").selectedIndex = Math.max(0,Math.min(i,positions.length-1));
  document.querySelector('[data-plot="event"]').click();
}
function adjacentEvent(direction) {
  if (mode !== "event") inspectEvent(direction>0 ? 0 : positions.length-1);
  else inspectEvent($("event").selectedIndex + direction);
}
$("event-prev").onclick = () => adjacentEvent(-1);
$("event-next").onclick = () => adjacentEvent(1);
rail.onkeydown = e => {
  if (["ArrowLeft","ArrowDown"].includes(e.key)) adjacentEvent(-1);
  else if (["ArrowRight","ArrowUp"].includes(e.key)) adjacentEvent(1);
  else if (e.key === "Home") inspectEvent(0);
  else if (e.key === "End") inspectEvent(positions.length-1);
  else if (e.key === "Enter" || e.key === " ") inspectEvent($("event").selectedIndex);
  else return;
  e.preventDefault();
};
function eventAt(clientX) {
  const rect = rail.getBoundingClientRect();
  const fraction = (clientX-rect.left)/rect.width;
  return positions.reduce((best,v,i)=>Math.abs(v-fraction)<Math.abs(positions[best]-fraction) ? i : best,0);
}
rail.onclick = e => inspectEvent(eventAt(e.clientX));
rail.onpointermove = e => {
  if (!plot || !positions.length || e.pointerType==="touch") return;
  const i=eventAt(e.clientX);
  const hover=rail.querySelector(".hover");
  if (rail.children[i] === hover) return;
  if (hover) hover.classList.remove("hover");
  rail.children[i].classList.add("hover");
  const preview = $("event-preview");
  preview.textContent = eventDescription(i).replace(" · ","\n");
  preview.hidden = false;
  const center = rail.offsetLeft + positions[i]*rail.clientWidth;
  const maxLeft = $("event-strip").clientWidth - preview.offsetWidth;
  preview.style.left = Math.max(0,Math.min(maxLeft,center-preview.offsetWidth/2))+"px";
  text("event-number",(i+1)+" / "+positions.length);
};
rail.onpointerleave = () => {
  $("event-preview").hidden = true;
  rail.querySelector(".hover")?.classList.remove("hover");
  if (plot) markEvent();
};

function ticks(lo, hi, count) {
  const raw = (hi - lo) / count;
  const scale = 10 ** Math.floor(Math.log10(raw));
  const step = [1,2,2.5,5,10].find(n => n * scale >= raw) * scale;
  const labels = [];
  for (let i = Math.ceil(lo / step); i <= Math.floor(hi / step) && labels.length < 24; i++) {
    const v = i * step;
    labels.push([v, Number(v.toPrecision(10)).toString()]);
  }
  return labels;
}

function draw() {
  if (!plot || !selected || !chart.clientWidth) return;
  markEvent();
  hideTip();
  const s = selected.signal;
  const {t,y,flux,period,power} = plot;
  const event = mode === "event";
  const fold = mode === "folded";
  const frequency = mode === "period";
  const raw = mode === "flux";
  const fitMode = mode === "fit" || mode === "residual";
  const model = selected.fit?.plot;
  if (fitMode && !model) return;
  const epoch = event ? s.sampled_events[Number($("event").value)]?.btjd : s.epoch_bjd_tdb - 2457000;
  const x = fitMode ? model.hours : frequency ? period : (!event && !fold ? t : t.map(v => {
    const dt = v - epoch;
    return 24 * (event ? dt : dt - Math.round(dt / s.period_d) * s.period_d);
  }));
  const values = fitMode ? (mode === "fit" ? model.flux : model.residual_ppm) : frequency ? power : raw ? flux : y;
  const xlab = fitMode ? "Hours from fitted center" : frequency ? "Trial period (days)" : event ? "Hours from predicted event" :
    fold ? "Hours from transit center" : "Time (BTJD)";
  const ylab = mode === "residual" ? "Residual (ppm)" : frequency ? "BLS likelihood power" : raw ? "PDCSAP (e⁻/s)" : "Relative flux";
  const span = Math.min(2.3 * s.duration_h, s.period_d * 12);
  const [xmin, xmax] = range || (fold || event ? [-span, span] : [x[0], x[x.length-1]]);
  let low = Infinity, high = -Infinity;
  const visible = [];
  for (let i=0; i<x.length; i++) {
    if (x[i] < xmin || x[i] > xmax || !Number.isFinite(values[i])) continue;
    low = Math.min(low, values[i]);
    high = Math.max(high, values[i]);
    if (fitMode) {
      const reference = mode === "fit" ? model.model[i] : 0;
      low = Math.min(low, reference);
      high = Math.max(high, reference);
    }
    visible.push(i);
  }
  const width = chart.clientWidth, height = chart.clientHeight, ratio = window.devicePixelRatio || 1;
  chart.width = width * ratio;
  chart.height = height * ratio;
  context.setTransform(ratio,0,0,ratio,0,0);
  context.fillStyle = color("panel");
  context.fillRect(0,0,width,height);
  coordinates = null;
  $("event").hidden = !event;
  $("zoom-tip").hidden = event;
  $("zoom-reset").disabled = !range;
  $("plot-save").disabled = visible.length === 0;
  empty($("legend"));
  text("plot-message", visible.length ? "" : "No samples in this interval. Reset zoom.");
  if (!visible.length) return;
  const half = s.duration_h / 2;
  const depth = s.depth_percent / 100;
  if (fold || event) { low = Math.min(low,1-depth); high = Math.max(high,1); }
  const padding = (high-low || 0.001) * 0.09;
  low = frequency ? 0 : low - padding;
  high += padding;
  const compact = width < 470;
  const left = compact ? 62 : 78, right = width - (compact ? 12 : 20), top = 17, bottom = height - 42;
  const X = v => left + (v - xmin) * (right - left) / (xmax-xmin);
  const Y = v => bottom - (v-low) * (bottom-top) / (high-low);
  coordinates = {left,right,top,bottom,xmin,xmax,low,high,x,values,visible,X,Y};
  const line = (x1,y1,x2,y2) => {
    context.beginPath();
    context.moveTo(x1,y1);
    context.lineTo(x2,y2);
    context.stroke();
  };
  context.fillStyle = color("muted");
  context.strokeStyle = color("line");
  context.lineWidth = .8;
  context.font = (compact ? "9" : "11") + "px " + color("mono");
  context.textAlign = "center";
  for (const [v,label] of ticks(xmin,xmax,compact ? 4 : 9)) {
    line(X(v),top,X(v),bottom);
    context.fillText(label,X(v),bottom+16,Math.max(35,(right-left)/5));
  }
  context.textAlign = "right";
  for (const [v,label] of ticks(low,high,6)) {
    line(left,Y(v),right,Y(v));
    context.fillText(label,left-7,Y(v)+3,left-26);
  }
  context.font = (compact ? "10" : "11")+"px "+color("mono");
  context.textAlign = "center";
  context.fillText(xlab,(left+right)/2,height-3);
  context.save();
  context.translate(11,(top+bottom)/2);
  context.rotate(-Math.PI/2);
  context.fillText(ylab,0,0);
  context.restore();
  context.save();
  context.beginPath();
  context.rect(left,top,right-left,bottom-top);
  context.clip();
  context.fillStyle = color("plot-dot");
  context.strokeStyle = color("plot-dot");
  if (frequency) {
    context.lineWidth = 1.2;
    context.beginPath();
    for (const i of visible) context.lineTo(X(x[i]),Y(values[i]));
    context.stroke();
    context.strokeStyle = color("plot-line");
    context.setLineDash([4,4]);
    line(X(s.period_d),top,X(s.period_d),bottom);
    add($("legend"),"span","BLS · block maxima");
    add($("legend"),"span","Refined period");
  } else {
    const size = visible.length > 1500 ? 1.6 : 3;
    context.globalAlpha = visible.length > 1500 ? .42 : .78;
    for (const i of visible) {
      context.fillRect(X(x[i])-size/2, Y(values[i])-size/2, size, size);
    }
    context.globalAlpha = 1;
    add($("legend"),"span", pretty(visible.length) + (fitMode ? " bins" : " samples"));
    if (fitMode) {
      context.strokeStyle = color("plot-line");
      context.lineWidth = 2;
      context.beginPath();
      for (const i of visible) context.lineTo(X(x[i]), Y(mode === "fit" ? model.model[i] : 0));
      context.stroke();
      add($("legend"),"span", mode === "fit" ? "BATMAN model" : "Zero residual");
    }
    if (fold || event) {
      context.strokeStyle = color("plot-line");
      context.lineWidth = 2;
      context.beginPath();
      for (const [xx,yy] of [[-span,1],[-half,1],[-half,1-depth],[half,1-depth],[half,1],[span,1]]) {
        context.lineTo(X(xx),Y(yy));
      }
      context.stroke();
      add($("legend"),"span","BLS box at unity");
    }
  }
  context.restore();
  chart.setAttribute("aria-label", runLabel(selected) + ". " + ylab + " against " + xlab + ". " + pretty(visible.length) + " displayed points. Drag horizontally to zoom, then reset with Escape.");
}

function resetZoom() { range = null; draw(); }
$("zoom-reset").onclick = resetZoom;
$("event").onchange = resetZoom;
$("modes").onclick = e => {
  if (!e.target.dataset.plot) return;
  mode = e.target.dataset.plot;
  for (const btn of $("modes").children) btn.setAttribute("aria-pressed", btn === e.target);
  resetZoom();
};
$("expand").onclick = () => {
  const active = $("viewer").classList.toggle("expanded");
  $("expand").setAttribute("aria-pressed", active);
  $("expand").setAttribute("aria-label", active ? "Restore plot size" : "Enlarge plot");
  $("expand").title = $("expand").getAttribute("aria-label");
};
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && !document.querySelector("dialog[open]")) {
    if ($("viewer").classList.contains("expanded")) $("expand").click();
    else if (range) resetZoom();
  }
});
new ResizeObserver(draw).observe(chart);
document.fonts.ready.then(draw);

function hideTip() {
  $("tooltip").hidden = true;
  $("reticle").hidden = true;
}
chart.onpointerdown = e => {
  if (!coordinates || e.button !== 0 || e.offsetX < coordinates.left || e.offsetX > coordinates.right) return;
  drag = e.offsetX;
  chart.setPointerCapture(e.pointerId);
  hideTip();
};
chart.onpointermove = e => {
  if (!coordinates) return;
  const {left,right,top,bottom,visible,x,values,X,Y} = coordinates;
  const mx = e.offsetX, my = e.offsetY;
  if (drag != null) {
    const box = $("marquee");
    box.hidden = false;
    const px = Math.min(right,Math.max(mx,left));
    Object.assign(box.style, {left:Math.min(px,drag)+"px", top:top+"px", width:Math.abs(drag-px)+"px", height:(bottom-top)+"px"});
    return;
  }
  const tip = $("tooltip");
  hideTip();
  if (mx < left || mx > right || my < top || my > bottom) return;
  let nearest = null, best = 22**2;
  for (const i of visible) {
    const dist = (X(x[i])-mx)**2 + (Y(values[i])-my)**2;
    if (dist < best) { nearest = i; best = dist; }
  }
  if (nearest == null) return;
  const k = nearest;
  const cross = $("reticle");
  cross.hidden = false;
  Object.assign(cross.style, {left:X(x[k])+"px",top:Y(values[k])+"px"});
  const label = mode === "fit" || mode === "residual" ?
    fmt(x[k],3," h") + "\n" + (mode === "fit" ? fmt(values[k],7," rel. flux") : fmt(values[k],1," ppm")) :
    mode === "period" ? "Period " + fmt(x[k],6," d") + "\nPower " + fmt(values[k],2) :
    "S" + plot.sector[k] + " · " + fmt(plot.t[k],6," BTJD") + "\n" + (mode === "flux" ? fmt(values[k],2," e⁻/s") : fmt(values[k],7," rel. flux"));
  tip.textContent = label;
  tip.hidden = false;
  tip.style.left = Math.max(1,Math.min(right-tip.offsetWidth,mx+10))+"px";
  tip.style.top = Math.max(1,my-tip.offsetHeight-8)+"px";
};
chart.onpointerup = e => {
  if (coordinates && drag != null && Math.abs(drag - e.offsetX) > 10) {
    const {left,right,xmin,xmax} = coordinates;
    const px = Math.min(right,Math.max(e.offsetX,left));
    const inverse = v => xmin+(v-left)*(xmax-xmin)/(right-left);
    if (Math.abs(px-drag) > 10 && xmax - xmin > .0001) {
      range = [inverse(Math.min(px,drag)),inverse(Math.max(px,drag))];
      draw();
    }
  }
  chart.onpointercancel();
};
chart.onpointercancel = () => { drag = null; $("marquee").hidden = true; };
chart.onpointerleave = hideTip;
$("plot-save").onclick = () => {
  if (!selected || !coordinates) return;
  const out = document.createElement("canvas");
  const scale = Math.max(1, 900/chart.width);
  out.width = chart.width * scale;
  out.height = chart.height * scale + 112;
  const ctx = out.getContext("2d");
  ctx.fillStyle = color("panel");
  ctx.fillRect(0,0,out.width,out.height);
  ctx.fillStyle = color("text");
  ctx.font = "700 20px " + color("display");
  ctx.fillText("ExoSeeker  /  Development control  /  " + runLabel(selected),20,34);
  ctx.font = "14px " + color("mono");
  ctx.fillText(document.querySelector("[data-plot][aria-pressed=true]").textContent + "  ·  " +
    Array.from($("legend").children).map(el=>el.textContent).join("  ·  ") +
    (mode === "event" ? "  ·  " + $("event").selectedOptions[0].text : ""),20,64);
  ctx.drawImage(chart,0,74,out.width,chart.height*scale);
  ctx.font = "14px " + color("mono");
  ctx.fillText("Run " + selected.id,20,out.height-11);
  const filename = "control-" + selected.id.slice(0,12) + "-" + mode + ".png";
  out.toBlob(blob => {
    if (!blob) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = filename;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),30000);
  });
};

function render(force = false) {
  const [route, requested] = location.hash.slice(1).split("/");
  view = Object.hasOwn(pages, route) ? route : "overview";
  text("page-title", pages[view]);
  for (const a of document.querySelectorAll("nav a")) {
    if (a.dataset.view === view) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  }
  if (!data) return;
  text("version", "v" + data.version);
  const workerLabel = data.paused ? "Paused" : data.worker;
  text("worker", "Worker · " + workerLabel);
  $("worker").className = "worker " + (data.paused ? "wait" : data.workers ? "good" : "");
  const previous = selected;
  selected = data.reports.find(r => r.id === requested) ||
    data.reports.find(r => r.id === previous?.id) || data.reports[0];
  const changed = selected?.id !== previous?.id;
  const extra = ["signals","studies","campaigns","submissions"].includes(view);
  $("metrics").hidden = view === "review" || extra;
  const focusedKpi = Array.from($("metrics").children).indexOf(document.activeElement);
  empty($("metrics"));
  if (!extra && view !== "review") metrics(data);
  if (focusedKpi >= 0) $("metrics").children[focusedKpi]?.focus({preventScroll:true});
  $("system-panel").hidden = view !== "system";
  $("submissions-panel").hidden = view !== "submissions";
  $("signals-panel").hidden = view !== "signals";
  $("campaigns-panel").hidden = view !== "campaigns";
  $("studies-panel").hidden = view !== "studies";
  $("workspace").hidden = extra || view === "system" || !selected;
  $("runs-panel").hidden = extra || view === "system";
  $("details").hidden = view !== "review" || !selected;
  if (extra || view === "system") {
    if ($("viewer").classList.contains("expanded")) $("expand").click();
    if (changed) { plotRequest?.abort(); plot = null; pendingPlotId = null; }
  }
  if (view === "submissions") { renderSubmissions(data, requested || selected?.id, force); return; }
  if (view === "signals") { renderSignals(data); return; }
  if (view === "campaigns") { renderCampaigns(data); return; }
  if (view === "studies") { renderStudies(data); return; }
  if (view === "system") { system(data); return; }
  if (selected) {
    const options = $("run");
    if (options.length !== data.reports.length || data.reports.some((r,i) => options.options[i]?.value !== r.id)) {
      empty(options);
      for (const r of data.reports) options.add(new Option(runLabel(r),r.id));
    }
    options.value = selected.id;
    const hasFit = Boolean(selected.fit?.plot);
    for (const btn of $("modes").children) {
      if (["residual", "fit"].includes(btn.dataset.plot)) btn.hidden = !hasFit;
    }
    if (!hasFit && ["residual", "fit"].includes(mode)) {
      mode = "folded";
      for (const btn of $("modes").children) btn.setAttribute("aria-pressed", btn.dataset.plot === mode);
    }
    signalSummary(selected);
    if (changed || $("review-form").dataset.key !== selected.id) {
      showDraft(selected);
      $("review-form").dataset.key = selected.id;
    }
    if (view === "review") { details(selected); reviewState(selected); followupPanel(selected); }
    if (changed || force || (!plot && pendingPlotId !== selected.id)) loadPlot(selected);
  }
  renderTable();
}

function choose(id) {
  const hash = "#" + view + "/" + id;
  history.pushState(null, "", hash);
  render();
}
function inspectRun(id) {
  choose(id);
  $("run").focus({preventScroll:true});
  const top = $("workspace").getBoundingClientRect().top;
  if (top < 0 || top > window.innerHeight * .5) $("workspace").scrollIntoView({block:"start"});
}
$("run").onchange = () => choose($("run").value);
window.addEventListener("hashchange", () => {
  if ($("viewer").classList.contains("expanded")) $("expand").click();
  render();
  if (location.hash !== "#content") window.scrollTo(0,0);
});

function setTheme(name) {
  document.documentElement.dataset.theme = name;
  document.querySelector('meta[name="theme-color"]').content = color("bg");
  icon(empty($("theme")), name === "light" ? "moon" : "sun");
  draw();
}
$("theme").onclick = () => {
  const theme = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  setTheme(theme);
  try { localStorage.setItem("exo-theme",theme); } catch {}
};
try { setTheme(localStorage.getItem("exo-theme") || "dark"); } catch { setTheme("dark"); }

async function refresh(force = false) {
  if ($("refresh").disabled) return;
  $("refresh").disabled = true;
  const version = changes;
  try {
    const response = await fetch("/api/status", {cache:"no-store"});
    if (!response.ok) throw Error();
    const latest = await response.json();
    if (changes !== version) return;
    data = latest;
    $("alert").hidden = true;
    text("stamp", "Updated " + new Date().toISOString().slice(11,19) + " UTC");
    render(force);
  } catch (err) {
    console.error(err);
    $("alert").hidden = false;
    text("alert", "Unable to refresh observatory status. Displayed information may be stale.");
    text("worker", "Unavailable");
    $("worker").className = "worker wait";
  } finally {
    $("refresh").disabled = false;
  }
}
async function post(path, body) {
  const response = await fetch(path, {
    method:"POST", headers:{"Content-Type":"application/json", "X-ExoSeeker":"review"},
    body: body && JSON.stringify(body)
  });
  if (!response.ok) throw Object.assign(Error(), {status:response.status});
  changes++;
  return response.json();
}

$("review-form").oninput = () => {
  requireNote();
  drafts.set(selected.id, {action:$("action").value, note:$("note").value});
  text("saved","");
};
$("review-form").onsubmit = async e => {
  e.preventDefault();
  if (busy || !selected) return;
  const id = selected.id;
  const body = {action:$("action").value, note:$("note").value.trim()};
  if ($("note").required && !body.note) {
    $("note").setCustomValidity("Please record a reason or research note.");
    $("note").reportValidity();
    return;
  }
  busy = true;
  $("save-review").disabled = $("action").disabled = $("note").disabled = true;
  $("saved").className = "";
  text("saved","Saving…");
  try {
    const result = await post("/api/runs/" + encodeURIComponent(id) + "/review", body);
    drafts.delete(id);
    const row = data.reports.find(r => r.id === id);
    if (row) Object.assign(row, result);
    if (selected?.id === id) {
      showDraft(selected);
      text("saved", "Review saved");
    }
    render();
  } catch {
    if (selected?.id === id) {
      $("saved").className = "error";
      text("saved","Save unverified. Refresh and check history before retrying.");
    }
  } finally {
    busy = false;
    $("action").disabled = $("note").disabled = false;
    $("save-review").disabled = selected?.state !== "completed";
  }
};
$("toggle-worker").onclick = async () => {
  if (systemPending) return;
  $("toggle-worker").disabled = systemPending = true;
  try {
    const result = await post("/api/worker/" + (data.paused ? "resume" : "pause"));
    data.paused = result.paused;
    render();
    await refresh();
  } catch {
    text("worker-feedback","Unable to verify the worker setting. Refresh to check the current state.");
  } finally {
    $("toggle-worker").disabled = systemPending = false;
  }
};

$("request-backup").onclick = async () => {
  $("request-backup").disabled=true;
  try {
    data.backups=await post("/api/backup");
    render();
    await refresh();
  } catch {
    text("backup-state","Request unverified. Refresh to check capacity and worker status.");
  }
};

setupTable();
$("refresh").onclick = () => refresh(true);
refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 15000);
