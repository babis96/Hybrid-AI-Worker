importScripts("parser.js","receipts.js");
let busy=false;
let cancelled=false;
const seen=new Map();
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

 const stored=await chrome.storage.local.get('hw35Receipts');
 seen.clear();for(const [k,v] of restoreReceipts(stored.hw35Receipts))seen.set(k,v);
 const deadline=Date.now()+720000;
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
 finally{busy=false;}
 })();return true;
});
