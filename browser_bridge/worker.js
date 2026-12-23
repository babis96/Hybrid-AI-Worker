importScripts("parser.js","auto_core.js");
let busy=false;
const seen=new Map();
async function read(){
 const url=chrome.runtime.getURL("offscreen.html");
 const contexts=await chrome.runtime.getContexts({contextTypes:["OFFSCREEN_DOCUMENT"],documentUrls:[url]});
 if(!contexts.length)await chrome.offscreen.createDocument({url:"offscreen.html",reasons:["CLIPBOARD"],justification:"Read clipboard for explicitly initiated Gemini proposal import"});
 const r=await chrome.runtime.sendMessage({target:"hw-offscreen"});
 if(!r||r.error||typeof r.value!=="string")throw Error("Clipboard unavailable");
 return r.value;
}
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(m?.target!=="hw-native-trial"||s.url!==chrome.runtime.getURL("popup.html"))return;
 if(busy){reply({error:"Busy"});return;}
 busy=true;
 (async()=>{
 try{
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!tab?.id||new URL(tab.url).origin!=="https://gemini.google.com")throw Error("Open Gemini first");
 const stored=await chrome.storage.local.get('hw33Receipts');
 seen.clear();for(const [k,v] of Object.entries(stored.hw33Receipts||{}))seen.set(k,v);
 const n=await copyOnce({read,extract,seen,wait:ms=>new Promise(r=>setTimeout(r,ms)),click:async()=>{
 const [r]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>{
 const buttons=[...document.querySelectorAll("button")].filter(b=>!b.disabled&&b.getClientRects().length&&/^(copy response|copy)$/i.test((b.getAttribute("aria-label")||b.getAttribute("title")||"").trim()));
 if(buttons.length!==1)return false;
 buttons[0].click();return true;
 }});
 if(!r?.result)throw Error("Copy button missing or ambiguous");
 },save:async raw=>{
 if(new TextEncoder().encode(raw).length>4096)throw Error("Proposal too large");
 await chrome.downloads.download({url:"data:text/plain;charset=utf-8,"+encodeURIComponent(raw),filename:"hw33-proposal.txt",saveAs:false,conflictAction:"uniquify"});
 }});
 await chrome.storage.local.set({hw33Receipts:Object.fromEntries(seen)});
 reply({count:n});
 }catch(e){reply({error:e.message});}
 finally{busy=false;await chrome.offscreen.closeDocument().catch(()=>{});}
 })();return true;
});
chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.create({id:"proposal",title:"Export selected Hybrid Worker proposal",contexts:["selection"],documentUrlPatterns:["https://gemini.google.com/*"]}));
chrome.contextMenus.onClicked.addListener(async(info,tab)=>{
 try {
 if(info.menuItemId!=="proposal")return;
 if(new URL(info.pageUrl).origin!=="https://gemini.google.com")throw Error("Unexpected origin");
 const s=(info.selectionText||"").trim();
 if(s.length>4096||!(s.startsWith("HW31_PROPOSAL:HW-SCHEDULED-001 ")||s.startsWith("HW33_PROPOSAL:")))throw Error("Invalid selection prefix or length");
 const url="data:text/plain;charset=utf-8,"+encodeURIComponent(s);
 const id=await chrome.downloads.download({url,filename:s.startsWith("HW33_PROPOSAL:")?"hw33-proposal.txt":"hw31-proposal.txt",saveAs:true,conflictAction:"uniquify"});
 console.info("Proposal download started",id);
 await chrome.action.setBadgeText({text:"OK"});
 } catch(e){console.error("Proposal export:",e.message);await chrome.action.setBadgeText({text:"ERR"});}
});