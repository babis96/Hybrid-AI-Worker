function parseCP(text,nonce){
 if(!/^[a-f0-9]{32}$/.test(nonce)) return null;
 for(const match of text.matchAll(/CP003_PROPOSAL:\s*(?:```(?:json)?\s*)?\[/g)){
  const start=match.index+match[0].length-1;
  let depth=0,quoted=false,escaped=false;
  for(let i=start;i<Math.min(text.length,start+65536);i++){
   const c=text[i];
   if(quoted){if(escaped)escaped=false;else if(c==='\\')escaped=true;else if(c==='"')quoted=false;continue;}
   if(c==='"'){quoted=true;continue;}
   if(c==='[')depth++;
   if(c===']'&&--depth===0){
    try{const a=JSON.parse(text.slice(start,i+1));if(Array.isArray(a)&&a.length===1&&a[0].nonce===nonce&&typeof a[0].replacement==='string'&&typeof a[0].path==='string'&&/^[a-f0-9]{64}$/.test(a[0].before_sha256))return 'CP003_PROPOSAL:'+JSON.stringify(a);}catch{}
    break;
   }
  }
 }
 return null;
}

document.getElementById('arm').onclick=async()=>{
 const status=document.getElementById('status');
 try{
 const nonce=(await (await fetch(chrome.runtime.getURL('arm.json'))).json()).nonce;
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(new URL(tab.url).origin!=='https://gemini.google.com')throw Error('Open Gemini');
 await chrome.scripting.executeScript({target:{tabId:tab.id},args:[nonce],func:(nonce)=>{
 function parseCP(text,nonce){
 if(!/^[a-f0-9]{32}$/.test(nonce)) return null;
 for(const match of text.matchAll(/CP003_PROPOSAL:\s*(?:```(?:json)?\s*)?\[/g)){
  const start=match.index+match[0].length-1;
  let depth=0,quoted=false,escaped=false;
  for(let i=start;i<Math.min(text.length,start+65536);i++){
   const c=text[i];
   if(quoted){if(escaped)escaped=false;else if(c==='\\')escaped=true;else if(c==='"')quoted=false;continue;}
   if(c==='"'){quoted=true;continue;}
   if(c==='[')depth++;
   if(c===']'&&--depth===0){
    try{const a=JSON.parse(text.slice(start,i+1));if(Array.isArray(a)&&a.length===1&&a[0].nonce===nonce&&typeof a[0].replacement==='string'&&typeof a[0].path==='string'&&/^[a-f0-9]{64}$/.test(a[0].before_sha256))return 'CP003_PROPOSAL:'+JSON.stringify(a);}catch{}
    break;
   }
  }
 }
 return null;
}

 const deadline=Date.now()+360000;
 const timer=setInterval(()=>{
 if(Date.now()>deadline){clearInterval(timer);return;}
 const s=document.querySelector('main')?.innerText||'';
 const raw=parseCP(s,nonce);
 if(!raw)return;
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([raw],{type:'text/plain'}));a.download='cp003-proposal.txt';a.click();clearInterval(timer);
 },2000);
 }});
 status.textContent='Armed for six minutes';
 }catch(e){status.textContent=e.message;}
};
