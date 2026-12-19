"use strict";

function renderHealth(m) {
  const body=empty($("soak"));
  if (!m?.samples) {
    add(body,"p","Awaiting a worker sample. Monitoring begins when the continuous worker starts.","fine");
    return;
  }
  const network=m.network;
  const panel=add(body,"div",null,"study-grid");
  pairs(add(panel,"dl"),[
    ["Samples recorded",pretty(m.samples)+" of "+pretty(m.target_samples)],
    ["First sample",when(m.first)],["Latest sample",when(m.last)],
    ["Missed intervals since first",pretty(m.missing_since_first)],
    ["Worker instances sampled",pretty(m.instances)],
    ["Paused or throttled samples",pretty(m.limited)]
  ]);
  pairs(add(panel,"dl"),[
    ["Last integrity check",when(m.integrity?.checked)],
    ["Latest invalid outputs",pretty(m.integrity?.bad)],
    ["Checks with issues in 48 h",pretty(m.audit_alerts)],
    ["Samples with job issues",pretty(m.issues)],
    ["Peak sampled worker memory",fmt(m.rss_peak/1048576,1," MiB")],
    ["Host network · down / up",network ? fmt(network.receive_bps/1024,1)+" / "+fmt(network.send_bps/1024,1," KiB/s") : "Awaiting adjacent samples"]
  ]);
  const trace=add(body,"div",null,"hour-trace");
  const last=Math.floor(Date.parse(m.as_of)/3600000);
  for (let hour=last-47;hour<=last;hour++) {
    const row=m.hourly.find(r=>r.hour===hour);
    const elem=add(trace,"span");
    elem.title=when(hour*3600)+" UTC · "+(row ? row.samples+" samples" : "No samples");
    if (row) {
      elem.className=row.issues?"warn":"covered";
      elem.style.opacity=String(0.35+0.65*Math.min(1,row.samples/30));
    }
  }
  add(body,"p","Each bar represents one UTC hour. Darker gaps indicate missing observations. Amber marks recorded job issues. Samples are taken between jobs every two minutes. A full chart alone cannot establish uninterrupted operation.","fine");
}

function sectionTitle(panel,tag,title,study) {
  const head=add(panel,"div",null,"flex");
  const block=add(head,"div");
  add(block,"p",tag,"eyebrow");
  add(block,"h2",title);
  if (study?.id) {
    const link=add(head,"a","Download study · "+fmt(study.size/1048576,1," MiB"),"button");
    link.href="/studies/"+study.id;
  }
}

function fraction(group) {
  return pretty(group.n)+" / "+pretty(group.total);
}

function metricBox(parent,name,value,info) {
  const card=add(parent,"div",null,"metric-box");
  add(card,"div",name,"subtle");
  add(card,"strong",value);
  add(card,"div",info,"fine");
}

function showCalibration(d) {
  const panel=empty($("live-study"));
  const c=d.calibration;
  const r=c?.report;
  sectionTitle(panel,"Synthetic calibration · development only","Matched trigger thresholds");
  const state=d.paused ? "Worker paused" : !d.workers ? "No active worker" : (c?.state || "Awaiting worker");
  const row=add(panel,"div",null,"flex");
  add(row,"span",state,"tag");
  if (c && c.state!=="not enabled" && c.state!=="complete") {
    const b=add(row,"button",c.paused ? "Resume study" : "Pause study");
    b.id="study-pause";
    b.onclick=async () => {
      b.disabled=true;
      try {
        const resp=await post("/api/calibration/"+(c.paused?"resume":"pause"));
        c.paused=resp.paused;
        showCalibration(d);
        await refresh();
      } catch { b.disabled=false; add(panel,"p","Could not verify the request. Refresh to check.","flag"); }
    };
  }
  if (r) {
    const stage=[["Calibration",r.calibration,1998],["Independent control trials",r.evaluation,2000],["New injections",r.injections,640]];
    const grid=add(panel,"div",null,"calibration-progress");
    for (const [label,n,total] of stage) {
      const c=add(grid,"div");
      add(c,"strong",label);
      add(c,"span",pretty(n)+" / "+pretty(total),"subtle");
      const bar=add(c,"progress");
      bar.max=total; bar.value=n;
      bar.setAttribute("aria-label",label);
    }
    add(panel,"p",pretty(r.completed)+" of "+pretty(r.total)+" paired checkpoints · "+when(Date.parse(r.updated)/1000)+" UTC","fine");
    if (r.stage==="complete") {
      add(panel,"p","Masking recovered "+pretty(r.masked)+" injections and subtraction recovered "+pretty(r.subtracted)+" of "+pretty(r.injections)+". Control triggers were "+r.triggers.masked+" and "+r.triggers.subtracted+" of "+r.evaluation+", respectively.");
    }
  }
  add(panel,"p","Two development stars. Each method has a separate threshold per host. The reference trigger budget uses randomized sign changes in time blocks. These trials do not estimate survey false positives.","fine");
}

function showPilot(study) {
  const panel=empty($("pilot-study"));
  sectionTitle(panel,"Held-out pilot · real TESS photometry","Known planets and eclipsing binaries",study);
  if (!study?.report) {add(panel,"p",study?.error || "No completed pilot has been imported.","fine");return;}
  const report=study.report;
  const cards=add(panel,"div",null,"metric-grid");
  for (const [label,k] of [["Planet signals recovered","planet_recovered"],["Binaries matched","eb_matched"],["Binaries matched and flagged","eb_flagged"],["Matched binaries without flags","eb_unflagged"]]) {
    const m=report.metrics[k];
    const range=m.wilson95?.map(n=>fmt(n*100,1,"%")).join(" – ");
    metricBox(cards,label,fraction(m),range ? "95% Wilson interval · "+range : "Interval unavailable");
  }
  const body=add(panel,"div",null,"overflow");
  body.id="pilot-cases";
  simpleTable(body.id,["TIC","Control","Sector","Reference (d)","BLS period (d)","Events","Outcome"],report.cases.map(r=>
    [r.tic,r.name,r.sector,fmt(r.reference_period_d,6),fmt(r.period_d,6),r.event_count,r.outcome]));
  Array.from(body.querySelectorAll("tbody tr")).forEach((row,i)=>{
    const r=report.cases[i];
    const expected=r.kind==="EB" ? "EB flagged" : "planet unflagged";
    row.lastChild.className=r.outcome===expected?"good":"flag";
    row.lastChild.title=r.flags.join(", ") || "No diagnostic flags";
  });
  add(panel,"p","Measurements were saved before scoring. Binary matches allow half and double periods. The last interval is conditional on matching the binary ephemeris. This small selected sample cannot establish a survey error rate.","fine");
}

function showPaired(study) {
  const panel=empty($("paired-study"));
  sectionTitle(panel,"Synthetic injections · two development stars","Recovery by period and radius ratio",study);
  if (!study?.report) {add(panel,"p",study?.error || "No completed paired study has been imported.","fine");return;}
  const r=study.report;
  const grid=add(panel,"div",null,"study-grid");
  for (const [key,label] of [["masked","Mask known transits"],["subtracted","Subtract a phase template"]]) {
    const block=add(grid,"div");
    add(block,"h3",label);
    add(block,"p",r[key]+" / "+r.injections+" recovered · "+r.triggers[key]+" / "+r.controls+" control triggers","study-result");
    const map=add(block,"div",null,"recovery-map");
    add(map,"span","P / Rp:R★","subtle");
    const radii=[...new Set(r.cells.map(x=>x.radius_ratio))];
    for (const k of radii) add(map,"span",fmt(k,3),"subtle");
    for (const cell of r.cells) {
      if (cell.radius_ratio===radii[0]) add(map,"span",cell.period.join("–")+" d","subtle");
      const n=cell[key];
      const tile=add(map,"strong",n+"/"+cell.n);
      tile.style.setProperty("--value", Math.round(9+50*n/cell.n)+"%");
      tile.title=fmt(n/cell.n*100,0,"% recovered")+" · "+label;
    }
  }
  add(panel,"p","Each cell shows recoveries out of injected trials. On the "+r.common.n+" trials with at least three observable events in both arms, masking recovered "+r.common.masked+" and subtraction recovered "+r.common.subtracted+". The methods triggered at different rates on controls. A larger recovery count alone cannot establish improved sensitivity.","fine");
}

function renderStudies(d) {
  showCalibration(d);
  for (const [name,render] of [["pilot",showPilot],["paired",showPaired]]) {
    const panel=$(name+"-study");
    const study=d.studies?.[name];
    const key=study?.id || study?.error || "missing";
    if (key!==panel.dataset.record) {
      render(study);
      panel.dataset.record=key;
    }
  }
}
