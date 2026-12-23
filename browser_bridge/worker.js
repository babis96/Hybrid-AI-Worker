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