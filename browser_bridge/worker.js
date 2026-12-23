chrome.runtime.onInstalled.addListener(()=>chrome.contextMenus.create({id:"proposal",title:"Export selected Hybrid Worker proposal",contexts:["selection"],documentUrlPatterns:["https://gemini.google.com/*"]}));
chrome.contextMenus.onClicked.addListener(async(info,tab)=>{
 if(info.menuItemId!=="proposal"||!tab?.url||new URL(tab.url).origin!=="https://gemini.google.com")return;
 const s=info.selectionText||"";
 if(s.length>4096||!s.startsWith("HW31_PROPOSAL:HW-SCHEDULED-001 "))return;
 const url="data:text/plain;charset=utf-8,"+encodeURIComponent(s);
 await chrome.downloads.download({url,filename:'hw31-proposal.txt',saveAs:true,conflictAction:'uniquify'});
});