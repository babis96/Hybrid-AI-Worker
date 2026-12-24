let busy=false,stop=false;
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(s.url!==chrome.runtime.getURL("popup.html"))return;
 if(m.target==="stop"){stop=true;reply({stopped:true});return;}
 if(m.target!=="arm"||busy)return;
 busy=true;stop=false;
 (async()=>{try{
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
 if(!tab?.id||new URL(tab.url).origin!=="https://gemini.google.com")throw Error("Open Gemini");
 const deadline=Date.now()+720000;
 await chrome.action.setBadgeText({text:"RUN"});
 while(!stop&&Date.now()<deadline){
 const [p]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:()=>document.querySelector("main")?.innerText||document.body.innerText});
 if(p.result.length>262144)throw Error("page bound");
 const matches=p.result.match(/HW36_PROPOSAL:[^\r\n]{1,4096}/g)||[];
 for(const raw of matches){
 let x;try{x=JSON.parse(raw.slice(14))}catch{continue}
 if(x.task_id!=="HW36-1"||x.nonce!=="PRIVATE036"||x.revision!==1)continue;
 if(stop)throw Error("Stopped");
 const id=await chrome.downloads.download({url:"data:text/plain;charset=utf-8,"+encodeURIComponent(raw),filename:"hw36-proposal.txt",saveAs:false,conflictAction:"uniquify"});
 for(let i=0;i<30&&!stop;i++){
 const [d]=await chrome.downloads.search({id});
 if(d?.state==="complete"){await chrome.action.setBadgeText({text:"OK"});reply({count:1});return;}
 if(d?.state==="interrupted")throw Error("Download interrupted");
 await new Promise(r=>setTimeout(r,500));
 }
 throw Error("Download incomplete");
 }
 await new Promise(r=>setTimeout(r,2000));
 }
 throw Error("Stopped or timed out");
 }catch(e){await chrome.action.setBadgeText({text:"ERR"});reply({error:e.message});}finally{busy=false;}})();return true;
});