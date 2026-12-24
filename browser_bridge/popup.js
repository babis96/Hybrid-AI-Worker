document.getElementById("import").addEventListener("click",async()=>{
 const button=document.getElementById("import"),status=document.getElementById("status");
 button.disabled=true;
 try{const r=await chrome.runtime.sendMessage({target:"hw-import",text:await navigator.clipboard.readText()});if(!r?.imported)throw Error(r?.error||"Import failed");status.textContent="Import processed";}
 catch(e){status.textContent="Import failed: "+e.message;}
 finally{button.disabled=false;}
});
document.getElementById("native").addEventListener("click",async()=>{const status=document.getElementById("status");try{const r=await chrome.runtime.sendMessage({target:"hw-native-trial"});status.textContent=r.error||(r.armed?"Armed until Stop":"Not armed");}catch(e){status.textContent=e.message;}});
document.getElementById("recover").addEventListener("click",async()=>{const status=document.getElementById("status");try{const r=await chrome.runtime.sendMessage({target:"hw-native-trial",recover:true});status.textContent=r.error||(r.armed?"Armed until Stop":"Not armed");}catch(e){status.textContent=e.message;}});
document.getElementById("stop").addEventListener("click",async()=>{await chrome.runtime.sendMessage({target:"hw-stop"});document.getElementById("status").textContent="Stop requested";});