"use strict";
importScripts("parser.js","auto_core.js","receipts.js","cp003.js","watch_core.js","receipt_store.js");
const alarm="hw-cp-poll";
let queue=Promise.resolve();
function serial(fn){const job=queue.then(fn);queue=job.catch(()=>{});return job;}
async function getReceipts(){
 const {hwReceiptsV2,cpReceipts}=await chrome.storage.local.get(["hwReceiptsV2","cpReceipts"]);
 const receipts=await loadReceiptStore(hwReceiptsV2,cpReceipts);
 if(hwReceiptsV2===undefined&&cpReceipts!==undefined){
  await chrome.storage.local.set({hwReceiptsV2:receipts});
  await chrome.storage.local.remove("cpReceipts");
 }
 return receipts;
}
function proposalsIn(text){
 return scanPage(text,part=>{
  const proposals=cpExtract(part).map(p=>({...p,filename:"cp003-proposal-"+p.nonce+".txt"}));
  for(const raw of extract(part)){
   const p=JSON.parse(raw.slice("HW33_PROPOSAL:".length));
   const canonical="HW33_PROPOSAL:"+JSON.stringify(Object.fromEntries(Object.keys(p).sort().map(k=>[k,p[k]])));
   proposals.push({nonce:p.task_id+"::"+p.nonce,raw:canonical,filename:"hw33-proposal-"+p.task_id+".txt"});
  }
  return proposals;
 });
}
async function ingest(text){
 const proposals=proposalsIn(text),receipts=await getReceipts();
 // Validate the full page before starting any downloads.
 const hashes=await Promise.all(proposals.map(p=>receiptHash(p.raw)));
 for(let i=0;i<proposals.length;i++)reserveReceipt(receipts,proposals[i].nonce,hashes[i]);
 for(let i=0;i<proposals.length;i++){
  const {nonce,raw,filename}=proposals[i],r=receipts[nonce];
  if(r.done)continue;
  // Persist the intent before calling the downloads API.
  await chrome.storage.local.set({hwReceiptsV2:receipts});
  const url="data:text/plain;charset=utf-8,"+encodeURIComponent(raw);
  let d=r.id===undefined?null:(await chrome.downloads.search({id:r.id}))[0];
  if(!d||d.url!==url||d.state==="interrupted")d=null;
  if(!d){
   const existing=(await chrome.downloads.search({url})).find(x=>x.state==="complete"||x.state==="in_progress");
   r.id=existing?existing.id:await chrome.downloads.download({url,filename,saveAs:false,conflictAction:"uniquify"});
   await chrome.storage.local.set({hwReceiptsV2:receipts});
   d=(await chrome.downloads.search({id:r.id}))[0];
  }
  if(d?.url===url&&d.state==="complete")r.done=true;
  else if(!d||d.state==="interrupted")delete r.id;
  await chrome.storage.local.set({hwReceiptsV2:receipts});
 }
 return proposals.length;
}
async function restore(){
 const {hwArm}=await chrome.storage.local.get("hwArm");
 const a=armState(hwArm);
 if(a.enabled&&a.conversations.length){
  if(!await chrome.alarms.get(alarm))await chrome.alarms.create(alarm,{periodInMinutes:0.5});
  await chrome.action.setBadgeText({text:"ARM"});
 }else{
  await chrome.alarms.clear(alarm);
  await chrome.action.setBadgeText({text:""});
 }
}
async function poll(){
 const {hwArm}=await chrome.storage.local.get("hwArm"),a=armState(hwArm);
 if(!a.enabled||!a.conversations.length)return;
 const tabs=await chrome.tabs.query({url:"https://gemini.google.com/*"});
 const plan=planPoll(a,tabs);
 await chrome.storage.local.set({hwArm:plan.state});
 let errors=0,scanned=0;
 for(const watch of plan.selected){
  try{
   const [page]=await chrome.scripting.executeScript({
    target:{tabId:watch.tabId},args:[watch.url,MAX_PAGE],
    func:(expected,max)=>{
     const u=new URL(location.href),url=u.origin+u.pathname.replace(/\/$/,"");
     if(url!==expected||u.username||u.password)return null;
     const text=document.querySelector("main")?.innerText||document.body?.innerText||"";
     return text.length>max?null:text;
    }
   });
   if(typeof page?.result!=="string")throw Error("Page unavailable");
   await ingest(page.result);
   scanned++;
  }catch{errors++;}
 }
 await chrome.storage.local.set({hwWatchStatus:{scanned,waiting:plan.waiting,errors,at:Date.now()}});
 await chrome.action.setBadgeText({text:errors?"ERR":plan.waiting?"WAIT":"ARM"});
}
async function recover(){await restore();await poll();}
chrome.runtime.onStartup.addListener(()=>serial(recover).catch(()=>{}));
chrome.runtime.onInstalled.addListener(()=>serial(recover).catch(()=>{}));
chrome.alarms.onAlarm.addListener(a=>{if(a.name===alarm)serial(poll).catch(()=>chrome.action.setBadgeText({text:"ERR"}));});
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(s.url!==chrome.runtime.getURL("popup.html"))return;
 if(!["hw-stop","hw-native-trial","hw-import","hw-status","hw-remove"].includes(m?.target))return;
 serial(async()=>{
  if(m.target==="hw-import"){
   if(typeof m.text!=="string")throw Error("Invalid clipboard");
   const count=await ingest(m.text);
   if(!count)throw Error("No valid proposal");
   return {imported:true,count};
  }
  const {hwArm,hwWatchStatus}=await chrome.storage.local.get(["hwArm","hwWatchStatus"]);
  if(m.target==="hw-status"){
   const a=armState(hwArm);
   return {armed:a.enabled,count:a.conversations.length,status:hwWatchStatus||null};
  }
  if(m.target==="hw-stop"){
   await chrome.storage.local.set({hwArm:{enabled:false}});
   await chrome.storage.local.remove("hwWatchStatus");
   await restore();return {stopped:true};
  }
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
  if(m.target==="hw-remove"){
   const url=geminiUrl(tab?.url);
   if(!url)throw Error("Open a Gemini conversation first");
   const a=armState(hwArm);
   a.conversations=a.conversations.filter(w=>w.url!==url);
   a.cursor=0;if(!a.conversations.length)a.enabled=false;
   await chrome.storage.local.set({hwArm:a});
   await restore();return {armed:a.enabled,count:a.conversations.length};
  }
  const a=addWatch(hwArm,tab);
  await chrome.storage.local.set({hwArm:a});
  await restore();await poll();
  return {armed:true,count:a.conversations.length};
 }).then(reply,e=>reply({error:e.message}));return true;
});
// A service worker may be restarted without an onStartup event.
serial(restore).catch(()=>chrome.action.setBadgeText({text:"ERR"}));
