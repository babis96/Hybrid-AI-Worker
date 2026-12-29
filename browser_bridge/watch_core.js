"use strict";
const MAX_WATCHES=128, POLL_TABS=8, MAX_PAGE=8*1024*1024;
function geminiUrl(value){
 if(typeof value!=="string")return null;
 try{
  const u=new URL(value);
  if(u.origin!=="https://gemini.google.com"||u.username||u.password||
     !/^\/(?:u\/\d+\/)?app(?:\/[A-Za-z0-9_-]{1,128})?\/?$/.test(u.pathname))return null;
  return u.origin+u.pathname.replace(/\/$/,"");
 }catch{return null;}
}
function armState(raw){
 if(!raw?.enabled)return {enabled:false,conversations:[],cursor:0};
 const source=Array.isArray(raw.conversations)?raw.conversations:[{url:raw.url,tabId:raw.tabId}];
 if(source.length>MAX_WATCHES)throw Error("Watch limit");
 const seen=new Set(), conversations=[];
 for(const item of source){
  const url=geminiUrl(item?.url);
  if(!url||seen.has(url)||!Number.isInteger(item.tabId)||item.tabId<0)throw Error("Invalid watch state");
  seen.add(url);conversations.push({url,tabId:item.tabId});
 }
 const cursor=Number.isInteger(raw.cursor)&&raw.cursor>=0&&conversations.length?raw.cursor%conversations.length:0;
 return {enabled:true,conversations,cursor};
}
function addWatch(raw,tab){
 const url=geminiUrl(tab?.url);
 if(!url||/\/app$/.test(url)||!Number.isInteger(tab.id)||tab.id<0)throw Error("Open a Gemini conversation first");
 const a=armState(raw);
 const old=a.conversations.find(x=>x.url===url);
 if(old)old.tabId=tab.id;
 else{
  if(a.conversations.length>=MAX_WATCHES)throw Error("Watch limit");
  a.conversations.push({url,tabId:tab.id});
 }
 a.enabled=true;
 return a;
}
function planPoll(raw,tabs,limit=POLL_TABS){
 const a=armState(raw), selected=[];
 if(!a.enabled||!a.conversations.length)return {state:a,selected,waiting:0};
 if(!Number.isInteger(limit)||limit<1||limit>MAX_WATCHES)throw Error("Invalid poll limit");
 const byUrl=new Map();
 for(const tab of tabs){
  const url=geminiUrl(tab?.url);
  if(!url||!Number.isInteger(tab.id))continue;
  if(!byUrl.has(url))byUrl.set(url,[]);
  byUrl.get(url).push(tab);
 }
 let visited=0,waiting=0;
 const n=a.conversations.length,start=a.cursor;
 waiting=a.conversations.filter(w=>{const m=byUrl.get(w.url)||[];return !m.some(t=>t.id===w.tabId)&&m.length!==1;}).length;
 while(visited<n&&selected.length<limit){
  const w=a.conversations[(start+visited)%n],matches=byUrl.get(w.url)||[];
  const tab=matches.find(t=>t.id===w.tabId)||(matches.length===1?matches[0]:null);
  if(tab){w.tabId=tab.id;selected.push({...w});}
  visited++;
 }
 a.cursor=(start+visited)%n;
 return {state:a,selected,waiting};
}
function scanPage(text,parse){
 if(typeof text!=="string"||text.length>MAX_PAGE)throw Error("Page too large");
 const found=new Map(),size=262144,step=131072;
 for(let i=0;i<text.length;i+=step){
  for(const p of parse(text.slice(i,i+size))){
   const prev=found.get(p.nonce);
   if(prev&&prev.raw!==p.raw)throw Error("Conflicting nonce");
   found.set(p.nonce,p);
  }
  if(i+size>=text.length)break;
 }
 return [...found.values()];
}
if(typeof module!=="undefined")module.exports={MAX_WATCHES,POLL_TABS,MAX_PAGE,geminiUrl,armState,addWatch,planPoll,scanPage};
