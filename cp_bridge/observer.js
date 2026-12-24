function parseCP(text,nonce){
 if(nonce!==null&&!/^[a-f0-9]{32}$/.test(nonce)) return null;
 for(const match of text.matchAll(/CP003_PROPOSAL:\s*(?:```(?:json)?\s*)?\[/g)){
  const start=match.index+match[0].length-1;
  let depth=0,quoted=false,escaped=false;
  for(let i=start;i<Math.min(text.length,start+65536);i++){
   const c=text[i];
   if(quoted){if(escaped)escaped=false;else if(c==='\\')escaped=true;else if(c==='"')quoted=false;continue;}
   if(c==='"'){quoted=true;continue;}
   if(c==='[')depth++;
   if(c===']'&&--depth===0){
    try{const a=JSON.parse(text.slice(start,i+1));if(Array.isArray(a)&&a.length===1&&/^[a-f0-9]{32}$/.test(a[0].nonce)&&(nonce===null||a[0].nonce===nonce)&&typeof a[0].replacement==='string'&&typeof a[0].path==='string'&&/^[a-f0-9]{64}$/.test(a[0].before_sha256))return 'CP003_PROPOSAL:'+JSON.stringify(a);}catch{}
    break;
   }
  }
 }
 return null;
}

async function scan(){
 const {armedUrl}=await chrome.storage.local.get('armedUrl');
 if(armedUrl!==location.href)return;
 for(const el of document.querySelectorAll('model-response')){
  const raw=parseCP(el.innerText||'',null);
  if(raw)await chrome.runtime.sendMessage({raw});
 }
}
if(typeof chrome!=='undefined'&&chrome.storage){let busy=false;setInterval(async()=>{if(busy)return;busy=true;try{await scan()}catch{}finally{busy=false}},3000);}
