"use strict";
const $ = id => document.getElementById(id);
const pages = {advisor:"Advisor",results:"My results",compare:"Model compare",lab:"Experiment lab"};
const dims = ["coding","reasoning","agentic","ambiguity","breadth","parallelism"];
const key = "advisor-preview-results-v1";
const outcomes = ["pending","success","partial","failure"];
let catalog = null, current = null, history = [], storageOK = true;
let activePage = null;

function element(tag,text,cls){
 const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);
 if(cls)n.className=cls;return n;
}
function set(id,value){$(id).textContent=String(value)}
function error(id,message){set(id,message||"");$(id).hidden=!message}
function number(value,digits=1){return typeof value==="number"&&Number.isFinite(value)?value.toFixed(digits):"—"}
function configuration(p){return p?[p.label,p.effort,p.execution_mode.replaceAll("_"," ")].join(" · "):"Not available"}
function row(target,cells){
 const tr=element("tr");
 cells.forEach((value,i)=>{const cell=element(i===0?"th":"td",value);if(i===0)cell.scope="row";tr.append(cell)});
 target.append(tr);
}
function list(id,items){$(id).replaceChildren(...items.map(value=>element("li",value)))}
async function api(path,body){
 const response=await fetch(path,body===undefined?{cache:"no-store"}:{
  method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),cache:"no-store"
 });
 let data;try{data=await response.json()}catch{throw Error("The server returned an unexpected response.")}
 if(!response.ok)throw Error(typeof data.error==="string"?data.error:"Request failed.");
 return data;
}
function navigate(){
 const requested=location.hash.slice(1);
 if(requested==="workspace")return;
 const page=Object.hasOwn(pages,requested)?requested:"advisor";
 for(const p of Object.keys(pages))$("page-"+p).hidden=p!==page;
 for(const link of $("navigation").querySelectorAll("a")){
  if(link.dataset.page===page)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current");
 }
 set("page-label",pages[page].toUpperCase());
 if(activePage!==null&&activePage!==page)$("workspace").focus({preventScroll:true});
 activePage=page;
 if(page==="compare"&&!catalog)loadCatalog();
 if(page==="results")renderHistory();
}
window.addEventListener("hashchange",navigate);
$("task").addEventListener("input",()=>set("char-count",$("task").value.length.toLocaleString()+" / 6,000"));
$("example").addEventListener("click",()=>{
 $("task").value="Review a fictional civil tender PDF, reconcile quantities in Excel, identify missing scope and prepare an RFI report.";
 $("task").dispatchEvent(new Event("input"));$("task").focus();
});
$("mode").addEventListener("change",()=>{
 $("consent-row").hidden=$("mode").value!=="ai";$("consent").checked=false;
});
async function metadata(){
 try{
  const m=await api("/api/meta");
  set("registry-status",m.current_models+" models · snapshot "+m.registry_as_of);
  set("version","v"+m.version+" · protected preview");
  const option=$("mode").querySelector('option[value="ai"]');
  option.disabled=m.ai_available!==true;
  set("mode-status",m.ai_available===true?
   "AI mode available. Rules mode is free of model calls and English-first.":
   "AI mode is prepared but disabled until a spending limit and activation are approved. Rules are English-first.");
 }catch(e){set("registry-status","Registry unavailable");set("mode-status","AI availability unknown. Rules mode only.")}
}
function renderDecision(response){
 const d=response.decision,a=response.analysis,p=d.primary;
 current={decision:d,analysis:a,priority:response.priority};
 $("decision-empty").hidden=true;$("decision").hidden=false;
 set("decision-title",p.label);set("model-id",p.provider+" / "+p.model_id);
 set("analysis-badge",a.mode==="ai"?"AI-classified":"Rules-based");
 set("effort",p.effort+" reasoning");set("execution",p.execution_mode.replaceAll("_"," "));
 set("score","Routing score "+number(p.score));
 set("reason",(p.reasons||[]).join(" "));
 set("analysis-summary",a.mode==="ai"?
  (a.summary||"")+" — classifier: "+a.classifier+" (unverified AI interpretation).":
  "Keyword-based task profile, mostly English. No language model was called.");
 const grid=$("profile-grid");grid.replaceChildren();
 for(const dim of dims){
  const m=element("div",undefined,"metric");
  m.append(element("span",dim),element("strong",number(d.profile[dim])+" / 5"));grid.append(m);
 }
 const categories=Object.keys(d.profile.categories||{});
 if(categories.length){const m=element("div",undefined,"metric");m.append(element("span","Detected category"),element("strong",categories.join(", ").replaceAll("_"," ")));grid.append(m)}
 const body=$("path-rows");body.replaceChildren();
 for(const [name,r] of [["Primary",p],["Cheaper fallback",d.cheaper_fallback],["Escalation",d.escalation]]){
  row(body,[name,r?.label||"Not available",r?.effort||"—",r?.execution_mode?.replaceAll("_"," ")||"—",number(r?.score)]);
 }
 list("triggers",d.escalation_triggers||[]);list("notes",[...(d.decision_notes||[]),...(d.personal_evidence||[]),"Registry snapshot: "+d.registry_as_of]);
 set("decision-status","");$("save").disabled=false;
 $("decision-title").focus();
}
$("advisor-form").addEventListener("submit",async event=>{
 event.preventDefault();
 const task=$("task").value.trim(),mode=$("mode").value;
 error("advisor-error","");
 if(!task){error("advisor-error","Describe a task first.");$("task").focus();return}
 if(mode==="ai"&&!$("consent").checked){error("advisor-error","Explicit consent is required for AI mode.");$("consent").focus();return}
 $("submit").disabled=true;$("advisor-form").setAttribute("aria-busy","true");
 set("advisor-status","Analyzing…");$("decision").hidden=true;$("decision-empty").hidden=false;current=null;
 try{renderDecision(await api("/api/decide",{task,priority:$("priority").value,provider:$("provider").value,mode,consent:mode==="ai"&&$("consent").checked}));
 set("advisor-status","Recommendation ready.")}
 catch(e){error("advisor-error",e.message);set("advisor-status","Analysis not completed.")}
 finally{$("submit").disabled=false;$("advisor-form").removeAttribute("aria-busy")}
});
$("copy").addEventListener("click",async()=>{
 if(!current)return;
 const d=current.decision;
 const text=["AI MODEL ADVISOR — RECOMMENDATION","Registry: "+d.registry_as_of,"Analysis: "+current.analysis.mode,"Primary: "+configuration(d.primary),"Fallback: "+configuration(d.cheaper_fallback),"Escalation: "+configuration(d.escalation),...(d.escalation_triggers||[])].join("\n");
 try{await navigator.clipboard.writeText(text);set("decision-status","Copied configuration, without task text.")}
 catch{set("decision-status","Clipboard unavailable. Select the recommendation manually.")}
});
function validHistory(value){
 if(!Array.isArray(value))return [];
 return value.slice(0,100).filter(r=>r&&typeof r==="object"&&typeof r.id==="string"&&typeof r.label==="string"&&typeof r.model_id==="string"&&typeof r.provider==="string"&&typeof r.effort==="string"&&typeof r.execution_mode==="string"&&typeof r.registry_as_of==="string"&&typeof r.saved_at==="string"&&outcomes.includes(r.outcome)).map(r=>({
  id:r.id.slice(0,80),label:r.label.slice(0,160),model_id:r.model_id.slice(0,160),provider:r.provider.slice(0,40),effort:r.effort.slice(0,40),execution_mode:r.execution_mode.slice(0,80),registry_as_of:r.registry_as_of.slice(0,40),saved_at:r.saved_at.slice(0,40),analysis:r.analysis==="ai"?"ai":"rules",outcome:r.outcome,cost_usd:typeof r.cost_usd==="number"&&Number.isFinite(r.cost_usd)&&r.cost_usd>=0?r.cost_usd:null,latency_seconds:typeof r.latency_seconds==="number"&&Number.isFinite(r.latency_seconds)&&r.latency_seconds>0?r.latency_seconds:null
 }));
}
try{history=validHistory(JSON.parse(localStorage.getItem(key)||"[]"))}catch{storageOK=false}
function persist(){
 try{localStorage.setItem(key,JSON.stringify(history));storageOK=true}
 catch{storageOK=false}
 return storageOK;
}
function storageMessage(){return storageOK?"Saved in this browser only.":"Browser storage unavailable; changes exist only for this page session."}
$("save").addEventListener("click",()=>{
 if(!current)return;
 if(history.length>=100){set("decision-status","History limit reached. Export and clear old records first.");return}
 const d=current.decision,p=d.primary;
 history.unshift({id:crypto.randomUUID(),label:p.label,model_id:p.model_id,provider:p.provider,effort:p.effort,execution_mode:p.execution_mode,registry_as_of:d.registry_as_of,saved_at:new Date().toISOString(),analysis:current.analysis.mode,outcome:"pending",cost_usd:null,latency_seconds:null});
 persist();$("save").disabled=true;set("decision-status",storageMessage()+" Open My results to record the outcome.");
});
function metricInput(label,value,min){
 const wrap=element("label",undefined,"field"),span=element("span",label),input=element("input");
 input.type="number";input.min=String(min);input.max="1000000";input.step="any";input.value=value??"";
 wrap.append(span,input);return [wrap,input];
}
function renderHistory(){
 set("history-count",history.length);
 const done=history.filter(r=>r.outcome!=="pending");
 set("history-summary",history.length?done.length+" observed outcomes · "+(history.length-done.length)+" pending. Small samples are not reliability estimates.":"No saved configurations yet. Run the Advisor and save a recommendation.");
 const container=$("history-list");container.replaceChildren();
 $("export-history").disabled=history.length===0;$("clear-history").disabled=history.length===0;
 for(const record of history){
  const item=element("article",undefined,"history-item");
  item.append(element("h3",record.label),element("p",configuration(record)+" · "+record.analysis+" · "+record.saved_at.slice(0,10),"small"));
  const form=element("form");const fields=element("div",undefined,"history-fields");
  const outcomeLabel=element("label",undefined,"field");outcomeLabel.append(element("span","Observed outcome"));
  const select=element("select");for(const v of outcomes){const option=element("option",v);option.value=v;select.append(option)}
  select.value=record.outcome;outcomeLabel.append(select);
  const [costWrap,cost]=metricInput("Actual cost (USD, optional)",record.cost_usd,0);
  const [timeWrap,time]=metricInput("Duration (seconds, optional)",record.latency_seconds,0.01);
  fields.append(outcomeLabel,costWrap,timeWrap);
  const save=element("button","Save outcome");save.type="submit";
  const remove=element("button","Remove");remove.type="button";
  const buttons=element("div",undefined,"actions");buttons.append(save,remove);form.append(fields,buttons);item.append(form);
  form.addEventListener("submit",event=>{
   event.preventDefault();
   if(!form.reportValidity())return;
   record.outcome=select.value;record.cost_usd=cost.value===""?null:Number(cost.value);record.latency_seconds=time.value===""?null:Number(time.value);
   persist();renderHistory();set("history-status",storageMessage());
  });
  remove.addEventListener("click",()=>{history=history.filter(r=>r.id!==record.id);persist();renderHistory();set("history-status","Record removed. "+storageMessage())});
  container.append(item);
 }
}
$("clear-history").addEventListener("click",()=>{
 if(!confirm("Clear all saved configurations and outcomes in this browser?"))return;
 history=[];persist();renderHistory();set("history-status","History cleared. "+storageMessage());
});
$("export-history").addEventListener("click",()=>{
 if(!history.length)return;
 const blob=new Blob([JSON.stringify({schema_version:1,records:history},null,2)],{type:"application/json"});
 const url=URL.createObjectURL(blob),link=element("a");link.href=url;link.download="advisor-results.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 set("history-status","Export requested. No task text included.");
});
function tokenCount(id){
 const el=$(id),value=Number(el.value);
 return el.value!==""&&Number.isInteger(value)&&value>=0&&value<=1000000?value:null;
}
function renderCatalog(){
 if(!catalog)return;
 const input=tokenCount("input-tokens"),output=tokenCount("output-tokens"),provider=$("catalog-provider").value;
 const models=catalog.models.filter(m=>provider==="all"||m.provider===provider);
 const body=$("catalog-rows");body.replaceChildren();
 for(const m of models){
  const cost=input===null||output===null?"—":"$"+((input*m.input_usd_per_mtok+output*m.output_usd_per_mtok)/1000000).toFixed(4);
  row(body,[m.label+" ("+m.model_id+")",m.provider,m.context_tokens.toLocaleString(),"$"+number(m.input_usd_per_mtok,2),"$"+number(m.output_usd_per_mtok,2),cost,m.efforts.join(", ")]);
 }
 set("catalog-status",models.length+" models · registry snapshot "+catalog.registry_as_of+" · verify current availability and prices before use");
 error("catalog-error",input===null||output===null?"Enter integer token counts between 0 and 1,000,000.":"");
}
async function loadCatalog(){
 error("catalog-error","");set("catalog-status","Loading catalog…");
 try{catalog=await api("/api/catalog");renderCatalog()}
 catch(e){set("catalog-status","Catalog unavailable. Reopen this page to retry.");error("catalog-error",e.message)}
}
for(const id of ["catalog-provider","input-tokens","output-tokens"])$(id).addEventListener("input",renderCatalog);
$("run-lab").addEventListener("click",async()=>{
 const b=$("run-lab");b.disabled=true;set("lab-status","Running rules engine…");error("lab-error","");$("lab-rows").replaceChildren();set("lab-task","");
 try{
  const result=await api("/api/experiment?scenario="+encodeURIComponent($("scenario").value));
  set("lab-task",result.task);
  for(const r of result.rows){
   const d=r.decision,p=d.primary;row($("lab-rows"),[r.priority,p.label,p.effort,p.execution_mode.replaceAll("_"," "),number(p.score),configuration(d.cheaper_fallback)]);
  }
  set("lab-status",result.rows.length+" real routing decisions · no model calls · registry "+result.registry_as_of);
 }catch(e){error("lab-error",e.message);set("lab-status","Experiment incomplete.")}
 finally{b.disabled=false}
});
navigate();metadata();
