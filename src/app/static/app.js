"use strict";
const $ = s => document.querySelector(s);
const labels = {
  "tamil-msme": ["Tamil MSME","Food business","store","#e0f1e9","#146850"],
  "farmer-pm-kisan": ["Farmer","PM-KISAN","leaf","#fdf0d9","#996113"],
  "senior": ["Senior citizen","Ayushman","heart","#fce6e5","#ab5148"],
  "ngo-12a-80g": ["NGO trust","12A & 80G","trust","#e9ebfc","#515799"]
};
let stages=[], examples={}, sample=null, records=[], selected=0, token=null, bundle=null, busy=false, tab="Overview";
const esc = value => String(value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icon = id => '<svg aria-hidden="true"><use href="#'+id+'"/></svg>';
const pretty = s => s.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());
const number = n => String(n).padStart(2,"0");
const json = data => "<pre>"+esc(JSON.stringify(data,null,2))+"</pre>";
const table = (rows,head=[]) => "<table>"+(head.length?"<thead><tr>"+head.map(h=>"<th>"+h+"</th>").join("")+"</tr></thead>":"")+"<tbody>"+rows.map(row=>"<tr>"+row.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+"</tbody></table>";
const facts = data => table(Object.entries(data).map(([k,v])=>[esc(pretty(k)),esc(Array.isArray(v)?v.join(", "):v)]));
const badge = status => '<span class="badge '+(["SUCCESS","PASS"].includes(status)?"success":"warning")+'">'+esc(status.replaceAll("_"," "))+"</span>";
const link = c => /^https?:\/\//.test(c.source_url)?'<a target="_blank" rel="noopener noreferrer" href="'+esc(c.source_url)+'">'+esc(c.rule_id)+" ↗</a>":esc(c.rule_id);
function markdown(text){
  // Render only headings, lists, links and tables produced by SevaLedger.
  const inline = line=>line.split(/(\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g).map(part=>{
    const m=part.match(/^\[(.+)\]\((https?:\/\/[^)\s]+)\)$/);
    return m?link({rule_id:m[1],source_url:m[2]}):esc(part);
  }).join("");
  let html="", rows=[];
  for(const line of text.split("\n")){
    if(line.startsWith("|")){
      if(!line.startsWith("|---")) rows.push(line.slice(1,-1).split("|").map(inline));
    } else if(line.startsWith("#")) html+="<h3>"+inline(line.replace(/^#+ /,""))+"</h3>";
    else if(line) html+="<p>"+inline(line.replace(/^- \[ \] /,"☐ "))+"</p>";
  }
  return html+(rows.length?table(rows.slice(1),rows[0]):"");
}
function download(name,text,type){
  const url=URL.createObjectURL(new Blob([text],{type}));
  const a=document.createElement("a");
  a.href=url; a.download=name; a.click();
  setTimeout(()=>URL.revokeObjectURL(url),5000);
}
async function api(path,data){
  const response=await fetch("/api/"+path,data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)}:{});
  if(!response.ok) throw Error((await response.json()).detail||"Request failed");
  return response.json();
}
function message(text=""){
  $("#notice").textContent=text; $("#notice").hidden=!text;
}
function reset(id=null,clear=true){
  sample=id; token=null; records=[]; selected=0; tab="Overview"; bundle=null;
  if(clear) $("#query").value=id?examples[id].query:"";
  $("#facts").open=false; $("#facts").hidden=!id;
  $("#facts div").innerHTML=id?facts(examples[id].facts):"";
  for(const btn of document.querySelectorAll(".case")) btn.setAttribute("aria-pressed",btn.dataset.id===id);
  message(); render();
}
function overview(stage){
  const r=stage.result;
  if(!r) return "<p>Processing stopped here. Edit the application or choose another scenario.</p>";
  switch(stage.stage){
    case "understand": return facts({language:r.profile.detected_locale,...r.profile.extracted_fields});
    case "specify": return facts({routes:[...new Set(r.candidate_schemes.map(c=>c.scheme_id))],jurisdictions:r.jurisdictions,locked_rules:r.locked_rule_ids.length});
    case "plan": return table(r.steps.map(s=>[esc(s.order),esc(s.check)]),["Order","Check"])+r.human_checkpoints.map(s=>"<p>"+esc(s)+"</p>").join("");
    case "build": return table(r.packets.map(p=>[esc(p.scheme_id),esc(p.document_checklist.join(", ")||"Check portal")]),["Route","Document checklist"]);
    case "verify": return r.remediation_steps.map(markdown).join("")+table(r.verdicts.map(v=>[link(v),badge(v.verdict),esc(v.explanation)]),["Rule","Result","Explanation"]);
    case "refine": return facts({before:r.before.status,after:r.after.status,recheck:r.re_verification_status,remediation_steps:r.remediation_steps.length});
    case "package": return facts({audit_SHA256:r.audit_trail_hash,citations:r.citations.length});
    case "automate": return facts({mode:"Dry run · no external actions",personal_reminder:r.reminders.join(", "),batch_profiles:r.batch_rows.length,webhook:r.payload.event+" · preview only"})+"<details><summary>Webhook payload</summary>"+json(r.payload)+"</details><details><summary>Scheduled tasks</summary>"+json(r.follow_up_tasks)+"</details>";
  }
}
function render(){
  const done=records.length, last=records.at(-1), finished=done&&!token;
  const disabled=busy||!$("#query").value.trim()||!stages.length;
  $("#run").disabled=disabled; $("#step").disabled=disabled||!!finished;
  $("#run span").textContent=busy?"Running…":finished?"Run again":done?"Run remaining":"Run all stages";
  $("#query").disabled=busy; $("#reset").disabled=busy;
  document.querySelectorAll(".case").forEach(btn=>btn.disabled=busy);
  $("#progress").textContent=done+" of 8 stages";
  $("#stages").innerHTML=stages.map((name,i)=>{
    const rec=records[i], ok=rec?.status==="SUCCESS";
    const state=rec?(ok?"done":"stopped"):i===done&&!finished?"upcoming":"";
    return '<button class="stage '+state+'" aria-label="'+number(i+1)+' '+pretty(name)+'" aria-current="'+(!!rec&&selected===i)+'" '+(!rec||busy?"disabled":"")+'><b>'+(ok?icon("check"):number(i+1))+"</b>"+pretty(name)+"</button>";
  }).join("");
  document.querySelectorAll(".stage").forEach((button,i)=>button.onclick=()=>{selected=i;tab="Overview";render()});
  $("#empty").hidden=!!done; $("#inspector").hidden=!done;
  if(!done)return;
  const stage=records[selected], r=stage.result;
  $("#title").textContent=number(selected+1)+" · "+pretty(stage.stage);
  $("#status").className=stage.status==="SUCCESS"?"success":"warning";
  $("#status").textContent=stage.status.replaceAll("_"," ");
  $("#explanation").textContent=stage.explanation;
  $("#models").innerHTML=stage.calls.length?stage.calls.map(c=>'<span class="badge">'+esc(c.model_name)+" · "+esc(c.reasoning_effort)+" effort · "+c.latency_ms+" ms</span>").join(""):'<span class="badge">Deterministic · no model call</span>';
  const tabs=["Overview","JSON","Sources ("+stage.citations.length+")"];
  if(r?.packets||r?.markdown_summary) tabs.push("English","தமிழ்","Markdown");
  $("#tabs").innerHTML=tabs.map(t=>'<button aria-pressed="'+(tab===t)+'">'+t+"</button>").join("");
  $("#tabs").querySelectorAll("button").forEach(b=>b.onclick=()=>{tab=b.textContent;render()});
  let content;
  if(tab==="Overview") content=overview(stage);
  else if(tab==="JSON") content=json(stage);
  else if(tab.startsWith("Sources")) content=stage.citations.length?table(stage.citations.map(c=>[link(c),esc(new URL(c.source_url).hostname)]),["Rule ID","Official source"]):"<p>No scheme rules have been matched yet.</p>";
  else {
    const texts=r.markdown_summary?[r.markdown_summary]:r.packets.map(p=>p.checklist_text);
    content=texts.map(t=>tab==="Markdown"?"<pre>"+esc(t.en+"\n\n"+t.ta)+"</pre>":markdown(t[tab==="English"?"en":"ta"])).join("");
  }
  $("#content").innerHTML=content; $("#content").scrollTop=0;
  $("#download").hidden=!bundle;
}
async function execute(all){
  if(busy)return;
  if(records.length&&!token)reset(sample,false);
  busy=true;message();render();
  try{
    do{
      const data=token?await api("next",{token}):await api("runs",sample?{sample}:{query:$("#query").value});
      records.push(data.stage); token=data.next; selected=records.length-1; tab="Overview";
      if(data.bundle)bundle=data.bundle;
      render();
      if(all&&token)await new Promise(resolve=>setTimeout(resolve,140));
    }while(all&&token);
  }catch(error){token=null;message(error.message)}
  finally{busy=false;render();if(innerWidth<941)$(".pipeline").scrollIntoView({block:"start"})}
}
$("#download").onclick=()=>download("ActionBundle.json",bundle,"application/json");
$("#step").onclick=()=>execute(false);
$("#run").onclick=()=>execute(true);
$("#query").oninput=()=>reset(null,false);
$("#reset").onclick=()=>reset();
$("#close").onclick=()=>$("#modal").close();
$("#batch").onclick=async()=>{
  $("#batch").disabled=true;
  try{
    const data=await api("batch",{});
    $("#rows").innerHTML=table(data.rows.map(row=>[row.case,esc(row.route),badge(row.status)]),["Case","Route","Screening"]);
    $("#csv").onclick=()=>download("screening.csv",data.csv,"text/csv");
    $("#modal").showModal();
  }catch(error){message(error.message)}
  finally{$("#batch").disabled=false}
};
async function init(){
  render();
  try{
    ({examples,stages}=await api("scenarios"));
    for(const [id,[title,desc,symbol,bg,fg]] of Object.entries(labels)){
      const btn=document.createElement("button");
      btn.className="case";btn.dataset.id=id;
      btn.innerHTML="<i>"+icon(symbol)+"</i><span>"+title+"<small>"+desc+"</small></span>";
      btn.style.setProperty("--bg",bg);btn.style.setProperty("--fg",fg);
      btn.onclick=()=>reset(id);
      $("#samples").append(btn);
    }
    reset("tamil-msme");
  }catch(error){message(error.message)}
}
init();
