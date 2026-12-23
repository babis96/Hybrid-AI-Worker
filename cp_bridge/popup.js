document.getElementById('arm').onclick=async()=>{
 const status=document.getElementById('status');
 try{
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(new URL(tab.url).origin!=='https://gemini.google.com')throw Error('Open Gemini');
 await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>{
 const deadline=Date.now()+360000;
 const timer=setInterval(()=>{
 if(Date.now()>deadline){clearInterval(timer);return;}
 const s=document.querySelector('main')?.innerText||'';
 for(const m of s.matchAll(/CP003_PROPOSAL:(\[[^\r\n]{1,60000}\])/g)){
 try{const p=JSON.parse(m[1]);if(p.length!==1||typeof p[0].replacement!=='string')continue;
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([m[0]],{type:'text/plain'}));a.download='cp003-proposal.txt';a.click();clearInterval(timer);return;}catch{}
 }
 },2000);
 }});
 status.textContent='Armed for six minutes';
 }catch(e){status.textContent=e.message;}
};