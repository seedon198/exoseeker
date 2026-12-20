"use strict";

// Optional offline browser check. Only the restored snapshot receives test writes.
const assert = require("node:assert/strict");
const {spawn, execFileSync} = require("node:child_process");
const {once} = require("node:events");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const readline = require("node:readline");
const {chromium} = require("playwright-core");

const root = path.resolve(__dirname, "..");
const python = path.join(root, ".venv/bin/python");
const childCode = String.raw`
import socket, sys, uvicorn
from pathlib import Path
from exoseeker.api import create_app
from exoseeker.backup import restore
from exoseeker.store import Store

store = Store(restore(Path(sys.argv[1]), Path(sys.argv[2]) / "store"))
if store.verify():
    raise RuntimeError("Restore failed verification")
app = create_app(store)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="error", proxy_headers=False))
    sock.listen(16)
    print(sock.getsockname()[1], flush=True)
    server.run(sockets=[sock])
`;

async function check(page, origin, tmp) {
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", msg => { if (msg.type() === "error") errors.push(msg.text()); });
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin || url.protocol === "blob:") return route.continue();
    errors.push("Unexpected outbound request");
    return route.abort();
  });
  page.setDefaultTimeout(12000);
  const status = async () => (await page.request.get(origin + "/api/status")).json();
  await page.goto(origin);
  await page.waitForSelector("#legend span");
  const original = await status();
  assert.equal(original.stars, 4);
  assert(original.reports.length >= 5);
  assert.equal(await page.locator("#runs tr").count(), Math.min(10,original.reports.length));
  const joint = original.reports.find(r => r.tic === 100100827 && r.sectors.join() === "2,3");
  assert(joint, "Expected known joint WASP-18 control");
  assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), "rgb(0, 0, 0)");
  assert(await page.evaluate(async () => {
    await document.fonts.ready;
    return ["Archivo", "IBM Plex Mono"].every(name => [...document.fonts].some(face =>
      face.family.replace(/['"]/g,"") === name && face.status === "loaded"));
  }));
  await page.keyboard.press("Control+k");
  await page.fill("#finder-input", "WASP18 S2 S3");
  assert.equal(await page.locator('#finder-results [role="option"]').count(), 1);
  await page.keyboard.press("Enter");
  await page.waitForFunction(id => document.querySelector("#run").value === id &&
    !document.querySelector("#event-strip").hidden, joint.id);
  const events = joint.signal.sampled_events;
  const rail = page.locator("#event-rail");
  assert.equal(await rail.locator("span").count(), events.length);
  await rail.press("End");
  assert.equal(await page.inputValue("#event"), String(events.length - 1));
  assert(await page.isDisabled("#event-next"));
  await page.click("#event-prev");
  assert.equal(await page.inputValue("#event"), String(events.length - 2));
  await rail.press("Home");
  await rail.press("ArrowRight");
  assert.equal(await page.inputValue("#event"), "1");
  await rail.click({position:{x:1,y:10}});
  assert.equal(await page.inputValue("#event"), "0");
  await page.click('[data-plot="folded"]');
  await page.click("#metrics .kpi:last-child");
  assert.equal(await page.inputValue("#filter"), "unreviewed");
  await page.click("#metrics .kpi:nth-child(2)");
  assert.equal(await page.inputValue("#filter"), "");
  for (const run of original.reports) {
    await page.selectOption("#run", run.id);
    await page.waitForSelector("#legend span");
    assert((await page.innerText("#signal-values")).includes(run.signal.period_d.toFixed(8)));
  }
  await page.selectOption("#run", joint.id);
  await page.waitForSelector("#legend span");
  const modes = ["flux", "detrended", "event", "period"];
  if (joint.fit) modes.push("fit", "residual");
  for (const mode of [...modes, "folded"]) {
    await page.click('[data-plot="' + mode + '"]');
    assert.equal(await page.getAttribute('[data-plot="' + mode + '"]', "aria-pressed"), "true");
    if (mode === "event") await page.selectOption("#event", "1");
    assert(await page.locator("#plot-save").isEnabled());
  }
  const {x,y,width} = await page.locator("#chart").boundingBox();
  await page.mouse.move(x + width * .4, y + 90);
  await page.mouse.down();
  await page.mouse.move(x + width * .7, y + 90);
  await page.mouse.up();
  assert(await page.locator("#zoom-reset").isEnabled());
  await page.click("#zoom-reset");
  const save = async (button, filename) => {
    const [download] = await Promise.all([page.waitForEvent("download"), page.click(button)]);
    const file = path.join(tmp, filename);
    await download.saveAs(file);
    return file;
  };
  const png = await save("#plot-save", "plot.png");
  assert.equal((await fs.readFile(png)).subarray(0,8).toString("hex"), "89504e470d0a1a0a");
  await page.fill("#query", "100100827");
  assert.equal(await page.locator("#runs tr").count(), original.reports.filter(r=>r.tic===100100827).length);
  await page.fill("#query", "");
  await page.click("#review-link");
  await page.waitForSelector("#review-panel");
  const binary = original.reports.find(r => r.aperture?.tpf_sha256);
  if (binary) {
    await page.selectOption("#run", binary.id);
    const maps = page.locator("#checks .difference-images canvas");
    await maps.first().waitFor();
    assert.equal(await maps.count(), 2);
    for (const map of await maps.all()) {
      assert(await map.evaluate(el => {
        const pixels = el.getContext("2d").getImageData(0, 0, el.width, el.height).data;
        return pixels.some((v,i) => i % 4 === 0 && v > 200);
      }));
    }
    await page.selectOption("#run", joint.id);
    await page.waitForSelector("#legend span");
  }
  if (joint.gaia) assert.equal(await page.locator("#checks tbody tr").count(), Math.min(5, joint.gaia.neighbors.length));
  if (joint.tls) assert((await page.innerText("#checks")).includes(joint.tls.period_d.toFixed(8)));
  if (joint.catalog) assert((await page.innerText("#checks")).includes(joint.catalog.status));
  await page.selectOption("#action", "rejected");
  await page.click("#save-review");
  assert(await page.locator("#note").evaluate(el => el.validity.valueMissing));
  const note = '<img src=x onerror=alert(1)> control smoke test';
  await page.selectOption("#action", "shortlisted");
  await page.fill("#note", note);
  await page.click("#save-review");
  await page.locator("#saved").filter({hasText:"Review saved"}).waitFor();
  await page.reload();
  await page.waitForSelector("#history li strong");
  assert.equal(await page.locator("#history li p").first().textContent(), note);
  assert.equal(await page.locator("#history img").count(), 0);
  const revised = (await status()).reports.find(r => r.id === joint.id);
  assert.equal(revised.review, "shortlisted");
  assert.equal(revised.history.length, joint.history.length + 1);
  assert.deepEqual(revised.signal, joint.signal);
  if (!joint.sensitivity) {
    await page.click("#request-sensitivity");
    await page.locator("#request-sensitivity:disabled").filter({hasText:"queued"}).waitFor();
    assert.equal((await status()).reports.find(r=>r.id===joint.id).sensitivity.state,"queued");
  }
  if (!original.catalog_pending) {
    await page.click("#request-catalog");
    await page.locator("#request-catalog:disabled").filter({hasText:"queued"}).waitFor();
    assert.equal((await status()).catalog_pending,true);
  }
  const zip = await save("#download-link", "evidence.zip");
  execFileSync(python, ["-c", String.raw`
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    if z.testzip() or "result.json" not in z.namelist() or any(sys.argv[2].encode() in z.read(name) for name in z.namelist()):
        raise ValueError("Report integrity or privacy check failed")
`, zip, note]);

  await page.click("#submission-link");
  await page.waitForSelector("#case-work:not([hidden])");
  assert.equal(await page.inputValue("#case-run"), joint.id);
  assert.equal(await page.locator("#case-checks details").count(),10);
  await page.click("#case-filters .cs-blocked");
  assert(await page.locator("#case-checks details[open]").count() >= 2);
  assert.equal(await page.locator("#case-checks details:not(.cs-blocked)").count(),0);
  await page.click("#case-filters .cs-all");
  await page.click("#case-toggle");
  assert.equal(await page.locator("#case-checks details[open]").count(),10);
  const privateNote = "Private test entry <img src=/no-image> & unknown aliases";
  await page.selectOption("#case-stage","novelty_review");
  await page.fill("#case-note", privateNote);
  await page.fill("#case-reference", "Private test citation");
  const other = original.reports.find(r => r.reference.name === "WASP-4 b");
  await page.selectOption("#case-run",other.id);
  await page.waitForSelector("#case-work:not([hidden])");
  assert.equal(await page.inputValue("#case-note"), "");
  const info = await (await page.request.get(origin+"/api/submissions/"+other.id)).json();
  assert.equal(await page.locator(".projection-grid > div").count(),info.windows.length);
  await page.selectOption("#case-run",joint.id);
  await page.waitForSelector("#case-work:not([hidden])");
  assert.equal(await page.inputValue("#case-note"), privateNote);
  assert.equal(await page.inputValue("#case-stage"),"novelty_review");
  // Another tab commits first. Editing may continue, but rebase requires a click.
  const journalURL = origin + "/api/submissions/" + joint.id;
  const start = await (await page.request.get(journalURL)).json();
  const second = await page.request.post(journalURL, {
    headers:{"X-ExoSeeker":"review",Origin:origin},
    data:{evidence_id:start.evidence_id,revision:start.revision,stage:"investigating",note:"Second tab"}
  });
  assert.equal(second.status(),200);
  await page.click("#refresh");
  await page.waitForSelector("#case-message button");
  assert(await page.isDisabled("#case-save"));
  assert.equal(await page.inputValue("#case-note"), privateNote);
  await page.click("#case-message button");
  await page.click("#case-save");
  await page.waitForFunction(() => document.querySelector("#case-feedback").textContent === "Saved locally.");
  await page.reload();
  await page.waitForSelector("#case-history strong");
  assert.equal(await page.locator("#case-history strong").first().textContent(),"Novelty review");
  assert.equal(await page.locator("#case-history p").first().textContent(),privateNote);
  assert.equal(await page.locator("#case-history img").count(),0);
  assert.equal(await page.locator("#case-history li").count(),start.revision+2);
  await page.click("#case-browser-title");
  assert.equal(await page.locator("#case-index a").count(),original.reports.length);
  assert.equal(await page.locator("#case-index a").first().getAttribute("href"),"#submissions/"+joint.id);
  assert((await page.locator("#case-index a").first().innerText()).includes("Novelty review"));
  await page.click("#case-browser-title");
  const packet = await save("#case-export","draft.zip");
  execFileSync(python, ["-c", String.raw`
import io,sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as z,zipfile.ZipFile(io.BytesIO(z.read("evidence.zip"))) as e:
    assert z.testzip() is None and e.testzip() is None and "manuscript.html" in z.namelist()
    for archive in (z,e):
        for name in archive.namelist():
            assert all(token.encode() not in archive.read(name) for token in sys.argv[2:])
`,packet,note,privateNote,"Private test citation","Second tab"]);
  assert.equal((await (await page.request.get(journalURL)).json()).revision,start.revision+2);
  await page.click("#case-review");
  await page.waitForSelector("#review-panel");
  assert.equal(await page.inputValue("#run"),joint.id);
  await page.click('nav [data-view="system"]');
  for (const expected of [!original.paused, original.paused]) {
    await page.click("#toggle-worker");
    await page.locator("#toggle-worker:enabled").waitFor();
    assert.equal((await status()).paused, expected);
  }
  await page.click('nav [data-view="campaigns"]');
  await page.waitForSelector("#campaigns-panel");
  if (original.campaigns?.length) {
    const first=original.campaigns[0];
    const card=page.locator("#campaign-list article").first();
    assert.equal(await card.locator(".visit-row").count(),first.targets.length);
    assert.equal(await card.locator("a.visit").count(),first.targets.flatMap(t=>t.runs).filter(r=>r.state==="completed").length);
    await card.locator("summary").click();
    if (first.state==="active") {
      for (const action of ["pause","resume"]) {
        await card.locator('[data-change="'+action+'"]').click();
        await page.fill('#campaign-form textarea',"Isolated browser test");
        await page.click("#campaign-apply");
        await card.locator('[data-change="'+(action==="pause"?"resume":"pause")+'"]').waitFor();
        assert(await card.locator("pre").isVisible());
      }
      await card.locator('[data-change="retire"]').click();
      await page.click("#campaign-cancel");
      const after=(await status()).campaigns[0];
      assert.equal(after.state,"active");
      assert.equal(after.history[0].reason,"Isolated browser test");
    }
  }
  await page.click('nav [data-view="studies"]');
  await page.waitForSelector("#studies-panel:not([hidden])");
  if(original.studies?.prospective?.report) assert.equal(await page.locator("#prospective-cases tbody tr").count(),8);
  if(original.studies?.pilot?.report) assert.equal(await page.locator("#pilot-cases tbody tr").count(),12);
  if(original.studies?.paired?.report) assert.equal(await page.locator(".recovery-map strong").count(),16);
  for(const name of ["multi","single"]) {
    if (original.studies?.[name]?.report) {
      const figure=page.locator("#"+name+"-study figure img");
      await figure.scrollIntoViewIfNeeded();
      await figure.evaluate(img=>img.decode());
      assert(await figure.evaluate(img=>img.naturalWidth>500));
    }
  }
  if(original.studies?.multi?.report) assert.equal(await page.locator("#multi-passes tbody tr").count(),3);
  if(original.calibration?.report) assert.equal(await page.locator("#live-study progress").count(),3);
  await page.click('nav [data-view="signals"]');
  if(original.signals?.groups?.length) await page.waitForSelector(".sg-detection");
  for (const [width, theme] of [[320,"dark"], [375,"light"], [740,"light"], [940,"dark"], [1366,"dark"]]) {
    await page.setViewportSize({width, height: 812});
    if (await page.getAttribute("html", "data-theme") !== theme) await page.click("#theme");
    assert.equal(await page.getAttribute("html", "data-theme"), theme);
    for (const view of ["overview", "review", "system","signals","studies","campaigns","submissions"]) {
      await page.click('nav [data-view="' + view + '"]');
      await page.waitForSelector('nav [data-view="' + view + '"][aria-current="page"]');
      if (view === "review" || view === "overview") await page.waitForSelector("#legend span");
      if (view === "submissions") await page.waitForSelector("#case-work:not([hidden])");
      const fits = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
      assert(fits, "Page overflow on " + view + " at " + width);
      if (view !== "overview" || width > 740) continue;
      const first = page.locator("#runs tr[data-key]").first();
      assert(await first.evaluate(el => el.closest("table").scrollWidth <= el.closest("table").parentNode.clientWidth));
      assert(await first.locator("a").isVisible());
      if (width === 375) {
        await page.selectOption("#sort-field", "2");
        const runs = original.reports.slice().sort((a,b) => b.signal.period_d - a.signal.period_d);
        assert.equal(await first.getAttribute("data-key"), runs[0].id);
        await page.click("#sort-order");
        assert.equal(await first.getAttribute("data-key"), runs.at(-1).id);
      }
    }
  }
  assert.deepEqual(errors, []);
}

async function main() {
  if (process.argv.length !== 3) throw Error("Usage: node scripts/check_dashboard.cjs SNAPSHOT");
  const tmp = await fs.mkdtemp(path.join(os.tmpdir(), "exoseeker-ui-"));
  let browser, server;
  try {
    server = spawn(python, ["-u", "-c", childCode, path.resolve(process.argv[2]), tmp], {
      cwd: root, env: {...process.env, PYTHONPATH: path.join(root,"src"), PYTHONDONTWRITEBYTECODE:"1"},
      stdio: ["ignore", "pipe", "inherit"]
    });
    const lines = readline.createInterface({input: server.stdout});
    const [port] = await Promise.race([
      once(lines,"line",{signal: AbortSignal.timeout(20000)}),
      once(server,"exit").then(() => {throw Error("Snapshot restore or server launch failed");})
    ]);
    assert(/^\d+$/.test(port));
    browser = await chromium.launch({executablePath: process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless:true});
    const page = await browser.newPage({viewport:{width:1360,height:1000}, acceptDownloads:true});
    await check(page, "http://127.0.0.1:" + port, tmp);
    console.log("PASS · local fonts, themes, quick switcher, event navigation, control reports, campaigns, charts, review persistence, submission rehearsals, concurrent edits, private exports, worker settings and mobile sorting");
  } finally {
    try {
      if (browser) await browser.close();
    } finally {
      if (server?.pid && server.exitCode === null && !server.signalCode) {
        const exited = once(server, "exit");
        server.kill("SIGTERM");
        const timeout = setTimeout(() => server.kill("SIGKILL"), 5000);
        await exited;
        clearTimeout(timeout);
      }
      await fs.rm(tmp, {recursive:true, force:true});
    }
  }
}

main().catch(err => {console.error(err); process.exitCode=1;});
