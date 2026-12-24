importScripts("parser.js","auto_core.js","receipts.js","cp003.js");
const alarm="hw-cp-poll";
let queue=Promise.resolve();
function serial(fn){const job=queue.then(fn);queue=job.catch(()=>{});return job;}
async function poll(){
 const {hwArm:a,cpReceipts:receipts={}}=await chrome.storage.local.get(["hwArm","cpReceipts"]);
 if(!a?.enabled)return;
 const tab=await chrome.tabs.get(a.tabId);
 if(!tab.url||new URL(tab.url).origin!=="https://gemini.google.com")return;
 const [page]=await chrome.scripting.executeScript({target:{tabId:a.tabId},func:()=>document.querySelector("main")?.innerText||document.body.innerText});
 for(const {nonce,raw} of cpExtract(page.result)){
  const previous=receipts[nonce];
  if(previous&&previous.raw!==raw)throw Error("Conflicting nonce");
  if(previous?.done)continue;
  let id=previous?.id;
  if(id===undefined){
   id=await chrome.downloads.download({url:"data:text/plain;charset=utf-8,"+encodeURIComponent(raw),filename:"cp003-proposal.txt",saveAs:false,conflictAction:"uniquify"});
   receipts[nonce]={raw,id,done:false};
   await chrome.storage.local.set({cpReceipts:receipts});
  }
  const [d]=await chrome.downloads.search({id});
  if(d?.state==="complete"){receipts[nonce].done=true;await chrome.storage.local.set({cpReceipts:receipts});}
  else if(!d||d.state==="interrupted"){delete receipts[nonce];await chrome.storage.local.set({cpReceipts:receipts});}
 }
}
async function restore(){
 const {hwArm}=await chrome.storage.local.get("hwArm");
 if(hwArm?.enabled){await chrome.alarms.create(alarm,{periodInMinutes:0.5});await chrome.action.setBadgeText({text:"ARM"});}
}
chrome.runtime.onStartup.addListener(()=>serial(restore));
chrome.runtime.onInstalled.addListener(()=>serial(restore));
chrome.alarms.onAlarm.addListener(a=>{if(a.name===alarm)serial(poll).catch(()=>chrome.action.setBadgeText({text:"ERR"}));});
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(s.url!==chrome.runtime.getURL("popup.html"))return;
 if(!["hw-stop","hw-native-trial"].includes(m?.target))return;
 serial(async()=>{
  if(m.target==="hw-stop"){await chrome.storage.local.set({hwArm:{enabled:false}});await chrome.alarms.clear(alarm);await chrome.action.setBadgeText({text:""});return {stopped:true};}
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
  if(!tab?.id||new URL(tab.url).origin!=="https://gemini.google.com")throw Error("Open Gemini first");
  await chrome.storage.local.set({hwArm:{enabled:true,tabId:tab.id}});
  await restore();await poll();return {armed:true};
 }).then(reply,e=>reply({error:e.message}));return true;
});
