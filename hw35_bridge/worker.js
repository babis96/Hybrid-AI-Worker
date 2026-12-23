importScripts("parser.js","auto_core.js","receipts.js");
let busy=false;
let cancelled=false;
const seen=new Map();
async function read(){
 const url=chrome.runtime.getURL("offscreen.html");
 const contexts=await chrome.runtime.getContexts({contextTypes:["OFFSCREEN_DOCUMENT"],documentUrls:[url]});
 if(!contexts.length)await chrome.offscreen.createDocument({url:"offscreen.html",reasons:["CLIPBOARD"],justification:"Read clipboard for explicitly initiated Gemini proposal import"});
 const r=await chrome.runtime.sendMessage({target:"hw-offscreen"});
 if(!r||r.error||typeof r.value!=="string")throw Error(r?.error||"Clipboard unavailable");
 return r.value;
}
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(s.url!==chrome.runtime.getURL("popup.html"))return;
 if(m?.target==="hw-stop"){cancelled=true;reply({stopped:true});return;}
 if(m?.target!=="hw-native-trial")return;
 if(busy){reply({error:"Busy"});return;}
 busy=true;cancelled=false;
 chrome.action.setBadgeText({text:'RUN'});
 (async()=>{
 try{
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!tab?.id||new URL(tab.url).origin!=="https://gemini.google.com")throw Error("Open Gemini first");
 if(m.recover===true){
 const [page]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>document.querySelector("main")?.innerText||document.body.innerText});
 const proposals=extract(page.result);
 if(proposals.length!==3)throw Error("Expected three visible proposals; found "+proposals.length);
 for(const raw of proposals)await chrome.downloads.download({url:"data:text/plain;charset=utf-8,"+encodeURIComponent(raw),filename:"hw35-proposal.txt",saveAs:false,conflictAction:"uniquify"});
 reply({count:3});return;
 }
 const stored=await chrome.storage.local.get('hw35Receipts');
 seen.clear();for(const [k,v] of restoreReceipts(stored.hw35Receipts))seen.set(k,v);
 const deadline=Date.now()+360000;
 let n=0;
 while(!cancelled&&seen.size<3&&Date.now()<deadline){
 const [page]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>document.querySelector("main")?.innerText||document.body.innerText});
 for(const raw of extract(page.result)){
 if(cancelled||Date.now()>=deadline)throw Error('Session stopped');
 const p=JSON.parse(raw.slice("HW35_PROPOSAL:".length));
 const key=p.task_id+"::"+p.nonce;
 const canonical=JSON.stringify(Object.fromEntries(Object.keys(p).sort().map(k=>[k,p[k]])));
 if(seen.has(key)){if(seen.get(key)!==canonical)throw Error("Conflicting receipt");continue;}
 const id=await chrome.downloads.download({url:"data:text/plain;charset=utf-8,"+encodeURIComponent(raw),filename:"hw35-proposal.txt",saveAs:false,conflictAction:"uniquify"});
 let complete=false;
 for(let i=0;i<30&&Date.now()<deadline;i++){
 const [d]=await chrome.downloads.search({id});
 if(d?.state==="complete"){complete=true;break;}
 if(d?.state==="interrupted")throw Error("Download interrupted");
 await new Promise(r=>setTimeout(r,500));
 }
 if(!complete)throw Error("Download not completed");
 seen.set(key,canonical);await chrome.storage.local.set({hw35Receipts:Object.fromEntries(seen)});n++;
 }
 if(seen.size<3)await new Promise(r=>setTimeout(r,2000));
 }
 if(cancelled)throw Error('Session stopped');
 if(seen.size!==3)throw Error("Batch incomplete");
 await chrome.action.setBadgeText({text:'OK'});
 reply({count:n});
 }catch(e){await chrome.action.setBadgeText({text:"ERR"});reply({error:e.message});}
 finally{busy=false;await chrome.offscreen.closeDocument().catch(()=>{});}
 })();return true;
});
chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.create({id:"proposal",title:"Export selected Hybrid Worker proposal",contexts:["selection"],documentUrlPatterns:["https://gemini.google.com/*"]}));
chrome.contextMenus.onClicked.addListener(async(info,tab)=>{
 try {
 if(info.menuItemId!=="proposal")return;
 if(new URL(info.pageUrl).origin!=="https://gemini.google.com")throw Error("Unexpected origin");
 const s=(info.selectionText||"").trim();
 if(s.length>4096||!(s.startsWith("HW31_PROPOSAL:HW-SCHEDULED-001 ")||s.startsWith("HW35_PROPOSAL:")))throw Error("Invalid selection prefix or length");
 const url="data:text/plain;charset=utf-8,"+encodeURIComponent(s);
 const id=await chrome.downloads.download({url,filename:s.startsWith("HW35_PROPOSAL:")?"hw35-proposal.txt":"hw31-proposal.txt",saveAs:true,conflictAction:"uniquify"});
 console.info("Proposal download started",id);
 await chrome.action.setBadgeText({text:"OK"});
 } catch(e){console.error("Proposal export:",e.message);await chrome.action.setBadgeText({text:"ERR"});}
});