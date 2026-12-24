document.getElementById("import").addEventListener("click",async()=>{
 const button=document.getElementById("import"),status=document.getElementById("status");
 button.disabled=true;
 try{const n=await importClipboard(()=>navigator.clipboard.readText(),o=>chrome.downloads.download(o),extract);status.textContent="Saved "+n+" proposal(s)";}
 catch(e){status.textContent="Import failed: "+e.message;}
 finally{button.disabled=false;}
});
document.getElementById("native").addEventListener("click",async()=>{const status=document.getElementById("status");try{const r=await chrome.runtime.sendMessage({target:"hw-native-trial"});status.textContent=r.error||(r.armed?"Armed until Stop":"Not armed");}catch(e){status.textContent=e.message;}});
document.getElementById("recover").addEventListener("click",async()=>{const status=document.getElementById("status");try{const r=await chrome.runtime.sendMessage({target:"hw-native-trial",recover:true});status.textContent=r.error||(r.armed?"Armed until Stop":"Not armed");}catch(e){status.textContent=e.message;}});
document.getElementById("stop").addEventListener("click",async()=>{await chrome.runtime.sendMessage({target:"hw-stop"});document.getElementById("status").textContent="Stop requested";});