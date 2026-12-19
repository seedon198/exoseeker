"use strict";

function campaignChange(c, action) {
  const form = $("campaign-form"), dialog = $("campaign-dialog"), apply = $("campaign-apply");
  const label = {pause:"Pause", resume:"Resume", retire:"Retire"}[action];
  const hints = {
    pause:"Current work may finish. Another active campaign can still use shared stages.",
    resume:"The worker can check the archive and process any outstanding named controls.",
    retire:"This permanently closes this version. Recorded evidence and history will be kept."
  };
  form.reset();
  text("campaign-action",label+" "+c.plan.name+" v"+c.plan.version+"?");
  text("campaign-hint",hints[action]);
  text("campaign-apply",label+" campaign");
  $("campaign-cancel").onclick = () => dialog.close();
  form.onsubmit = async e => {
    e.preventDefault();
    const reason = form.elements.reason.value.trim();
    if (!reason) { form.elements.reason.focus(); return; }
    apply.disabled = true;
    const body = {revision:c.revision,reason};
    if (action === "retire") body.confirm = "retire";
    try {
      const result = await post("/api/campaigns/"+c.id+"/"+action,body);
      text("campaign-feedback", c.plan.name+" v"+c.plan.version+" is "+result.state+".");
    } catch {
      text("campaign-feedback","Could not verify this change. Review the latest history before retrying.");
    } finally {
      dialog.close();
      apply.disabled = false;
      await refresh();
    }
  };
  dialog.showModal();
  form.elements.reason.focus();
}

function campaignTarget(parent,t) {
  const row = add(parent,"div",null,"visit-row");
  const host = add(row,"div");
  add(host,"strong",t.host);
  add(host,"span","TIC "+t.tic+" · priority "+t.priority,"fine");
  const archive = add(row,"div");
  const h = t.archive;
  add(archive,"strong",h.success ? t.available+" eligible products" : "Awaiting inventory");
  add(archive,"span",h.error || (h.page>1 ? "Reading page "+h.page : h.success ? "Checked "+when(h.success)+" UTC" : "No complete snapshot"),h.error?"flag fine":"fine");
  if(t.detail?.startsWith("Missing")) add(archive,"span",t.detail,"flag fine");
  const visits = add(row,"div",null,"visit-links");
  for (const [i,s] of t.sectors.entries()) {
    const run=t.runs.find(r=>r.step===i);
    const link=add(visits,run?.state==="completed"?"a":"div",null,"visit");
    const label = i ? "Sectors "+t.sectors.slice(0,i+1).join(" + ") : "Sector "+s;
    add(link,"span",label);
    if(link.tagName==="A") {
      link.href="#review/"+run.run;
      link.setAttribute("aria-label",t.host+" · "+label+" · "+run.outcome);
      statusBadge(link,run,true);
    } else add(link,"span",run?.state || "Pending admission","subtle");
  }
}

function renderCampaigns(d) {
  const root=$("campaign-list");
  const content=JSON.stringify([d.campaigns,d.campaign_error,d.paused,d.workers]);
  if(root.dataset.content===content) return;
  const expanded=new Set([...root.querySelectorAll("details[open]")].map(n=>n.id));
  empty(root);
  if(d.campaign_error) add(root,"p",d.campaign_error,"flag");
  else if(!d.campaigns?.length) add(root,"p","No registered campaigns. Register a versioned control plan using the local CLI.","card");
  for(const c of d.campaigns || []) {
    const plan=c.plan, panel=add(root,"article",null,"card study");
    const line=add(panel,"div",null,"flex");
    const title=add(line,"div");
    add(title,"div","Control plan · v"+plan.version,"eyebrow");
    const heading=add(title,"div",null,"campaign-title");
    add(heading,"h2",plan.name.replaceAll("-"," ").replace(/^./,s=>s.toUpperCase()));
    add(heading,"span",c.state,"badge "+(c.state==="active"?"good":""));
    if(c.state!=="retired") {
      const actions=add(line,"div",null,"campaign-buttons");
      for(const action of [c.state==="active"?"pause":"resume","retire"]) {
        const b=add(actions,"button",action==="pause"?"Pause":action==="resume"?"Resume":"Retire");
        b.dataset.change=action;
        b.onclick=()=>campaignChange(c,action);
      }
    }
    add(panel,"p",plan.objective,"campaign-objective");
    if(c.state==="active" && (c.limited || d.paused || !d.workers)) {
      add(panel,"p",d.paused?"Worker paused":!d.workers?"No recent worker heartbeat":"Waiting for resources · "+c.limited,"flag");
    }
    const total=c.targets.reduce((n,t)=>n+t.sectors.length,0);
    const runs=c.targets.flatMap(t=>t.runs), done=runs.filter(r=>r.state==="completed").length;
    const metrics=add(panel,"div",null,"metric-grid");
    const jobs=Object.values(c.jobs).reduce((n,j)=>n+j,0);
    metricBox(metrics,"Visits reported",done+" / "+total,c.targets.length+" control stars");
    metricBox(metrics,"Completed stages",(c.jobs.completed||0)+" / "+jobs,"Distinct jobs including reuse");
    metricBox(metrics,"Stage time",fmt(c.stage_seconds,1," s"),"Successful attempts, including reuse");
    metricBox(metrics,"Inventory interval",pretty(plan.poll_hours)+" h","Public MAST metadata");
    const visits=add(panel,"div",null,"visits");
    c.targets.forEach(t=>campaignTarget(visits,t));
    const details=add(panel,"details",null,"campaign-more");
    details.id="plan-"+c.id;
    details.open=expanded.has(details.id);
    add(details,"summary","Configuration and action history");
    const cfg=add(details,"div",null,"study-grid");
    const limits=plan.budget;
    pairs(add(cfg,"dl"),[
      ["Method",plan.method],["CPU / memory thresholds",limits.cpu_percent+"% / "+limits.memory_percent+"%"],
      ["Storage / free reserve",limits.storage_mb+" / "+limits.reserve_mb+" MiB"],
      ["Archive requests",limits.requests_per_minute+" per minute"],
      ["Transfer cap",fmt(limits.bytes_per_second/1048576,2," MiB/s")]
    ]);
    const history=add(cfg,"div",null,"campaign-history");
    c.history.forEach(item=>{
      add(history,"strong",item.state+" · "+when(item.recorded)+" UTC");
      add(history,"p",item.reason,"fine");
    });
    add(details,"pre",JSON.stringify({sha256:c.id,plan},null,2));
  }
  root.dataset.content=content;
}
