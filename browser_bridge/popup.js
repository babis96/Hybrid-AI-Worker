document.getElementById("import").addEventListener("click",async()=>{
 const button=document.getElementById("import"),status=document.getElementById("status");
 button.disabled=true;
 try{const n=await importClipboard(()=>navigator.clipboard.readText(),o=>chrome.downloads.download(o),extract);status.textContent="Saved "+n+" proposal(s)";}
 catch(e){status.textContent="Import failed: "+e.message;}
 finally{button.disabled=false;}
});