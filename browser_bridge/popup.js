"use strict";
const status=document.getElementById("status");
async function send(target,extra={}){
 const r=await chrome.runtime.sendMessage({target,...extra});
 if(!r||r.error)throw Error(r?.error||"Worker unavailable");
 return r;
}
async function show(){
 const r=await send("hw-status");
 status.textContent=r.armed?"Armed · "+r.count+" conversations":"Stopped";
 if(r.status)status.textContent+=" · Last scan "+r.status.scanned+" · waiting "+r.status.waiting+" · errors "+r.status.errors;
}
function bind(id,fn){
 document.getElementById(id).addEventListener("click",async()=>{
  try{await fn();}catch(e){status.textContent=e.message;}
 });
}
bind("import",async()=>{
 const r=await send("hw-import",{text:await navigator.clipboard.readText()});
 status.textContent="Import processed · "+r.count+" proposals";
});
for(const id of ["native","recover"])bind(id,async()=>{await send("hw-native-trial");await show();});
bind("remove",async()=>{await send("hw-remove");await show();});
bind("stop",async()=>{await send("hw-stop");await show();});
show().catch(e=>{status.textContent=e.message;});
