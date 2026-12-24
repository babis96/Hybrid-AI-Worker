importScripts("parser.js","auto_core.js","receipts.js","cp003.js");
const alarm="hw-cp-poll";
let queue=Promise.resolve();
function serial(fn){const job=queue.then(fn);queue=job.catch(()=>{});return job;}
async function poll(){
 const {hwArm:a,cpReceipts:receipts={}}=await chrome.storage.local.get(["hwArm","cpReceipts"]);
 if(!a?.enabled)return;
 let tab;
 try{tab=await chrome.tabs.get(a.tabId);}catch{}
 if(!tab||tab.url!==a.url){
  const matches=(await chrome.tabs.query({url:"https://gemini.google.com/*"})).filter(t=>t.url===a.url);
  if(matches.length!==1)return;
  tab=matches[0];a.tabId=tab.id;await chrome.storage.local.set({hwArm:a});
 }
 if(!tab.url||new URL(tab.url).origin!=="https://gemini.google.com")return;
 const [page]=await chrome.scripting.executeScript({target:{tabId:a.tabId},func:()=>document.querySelector("main")?.innerText||document.body.innerText});
 return ingest(page.result);
}
async function ingest(text){
 const {cpReceipts:receipts={}}=await chrome.storage.local.get("cpReceipts");
 const proposals=cpExtract(text).map(p=>({...p,filename:"cp003-proposal-"+p.nonce+".txt"}));
 for(const raw of extract(text)){
  const p=JSON.parse(raw.slice("HW33_PROPOSAL:".length));
  const canonical="HW33_PROPOSAL:"+JSON.stringify(Object.fromEntries(Object.keys(p).sort().map(k=>[k,p[k]])));
  proposals.push({nonce:p.task_id+"::"+p.nonce,raw:canonical,filename:"hw33-proposal-"+p.task_id+".txt"});
 }
 for(const {nonce,raw,filename} of proposals){
  const previous=receipts[nonce];
  if(previous&&previous.raw!==raw){console.error("Conflicting nonce",nonce);continue;}
  if(previous?.done)continue;
  let id=previous?.id;
  if(id===undefined){
   const url="data:text/plain;charset=utf-8,"+encodeURIComponent(raw);
   receipts[nonce]={raw,done:false};
   await chrome.storage.local.set({cpReceipts:receipts});
   const existing=(await chrome.downloads.search({url})).filter(d=>d.state==="complete"||d.state==="in_progress");
   id=existing.length?existing[0].id:await chrome.downloads.download({url,filename,saveAs:false,conflictAction:"uniquify"});
   receipts[nonce]={raw,id,done:false};
   await chrome.storage.local.set({cpReceipts:receipts});
  }
  const [d]=await chrome.downloads.search({id});
  if(d?.state==="complete"){receipts[nonce].done=true;await chrome.storage.local.set({cpReceipts:receipts});}
  else if(!d||d.state==="interrupted"){receipts[nonce]={raw,done:false};await chrome.storage.local.set({cpReceipts:receipts});}
 }
}
async function restore(){
 const {hwArm}=await chrome.storage.local.get("hwArm");
 if(hwArm?.enabled){await chrome.alarms.create(alarm,{periodInMinutes:0.5});await chrome.action.setBadgeText({text:"ARM"});}
}
async function recover(){await restore();await poll();}
chrome.runtime.onStartup.addListener(()=>serial(recover).catch(console.error));
chrome.runtime.onInstalled.addListener(()=>serial(recover).catch(console.error));
chrome.alarms.onAlarm.addListener(a=>{if(a.name===alarm)serial(poll).catch(()=>chrome.action.setBadgeText({text:"ERR"}));});
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(s.url!==chrome.runtime.getURL("popup.html"))return;
 if(!["hw-stop","hw-native-trial","hw-import"].includes(m?.target))return;
 serial(async()=>{
  if(m.target==="hw-import"){if(typeof m.text!=="string")throw Error("Invalid clipboard");await ingest(m.text);return {imported:true};}
  if(m.target==="hw-stop"){await chrome.storage.local.set({hwArm:{enabled:false}});await chrome.alarms.clear(alarm);await chrome.action.setBadgeText({text:""});return {stopped:true};}
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
  if(!tab?.id||new URL(tab.url).origin!=="https://gemini.google.com")throw Error("Open Gemini first");
  await chrome.storage.local.set({hwArm:{enabled:true,tabId:tab.id,url:tab.url}});
  await restore();await poll();return {armed:true};
 }).then(reply,e=>reply({error:e.message}));return true;
});
