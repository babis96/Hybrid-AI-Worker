"use strict";
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const crypto=require("node:crypto").webcrypto;
const root=__dirname;
const clone=x=>x===undefined?undefined:structuredClone(x);
function proposal(i){
 return "CP003_PROPOSAL:"+JSON.stringify([{before_sha256:"a".repeat(64),nonce:i.toString(16).padStart(32,"0"),path:"module.mjs",replacement:"new"}]);
}
function fixture(n){
 const tabs=Array.from({length:n},(_,i)=>({id:i+1,url:"https://gemini.google.com/app/chat"+(i+1),text:proposal(i+1)}));
 const data={},downloads=[],alarms=new Map(),events={},reads=[];
 let failAfterDownload=false,nextState="complete";
 const event=name=>({addListener(fn){events[name]=fn;}});
 const chrome={
  storage:{local:{
   async get(keys){
    if(keys===undefined)return clone(data);
    if(typeof keys==="string")keys=[keys];
    return Object.fromEntries(keys.filter(k=>Object.hasOwn(data,k)).map(k=>[k,clone(data[k])]));
   },
   async set(obj){
    if(failAfterDownload&&obj.hwReceiptsV2&&Object.values(obj.hwReceiptsV2).some(r=>r.id!==undefined)){
     failAfterDownload=false;throw Error("simulated termination");
    }
    Object.assign(data,clone(obj));
   },
   async remove(keys){for(const k of Array.isArray(keys)?keys:[keys])delete data[k];}
  }},
  tabs:{async query(q){return clone(q.active?[tabs[0]]:tabs);}},
  scripting:{async executeScript({target,args,func}){
   const t=tabs.find(x=>x.id===target.tabId);if(!t)throw Error("closed");
   reads.push(t.id);
   const env={URL,location:{href:t.actualUrl||t.url},document:{querySelector:()=>({innerText:t.text}),body:{innerText:t.text}}};
   return [{result:vm.runInNewContext("("+func.toString()+")",env)(...args)}];
  }},
  downloads:{
   async search(q){return clone(downloads.filter(d=>q.id!==undefined?d.id===q.id:d.url===q.url));},
   async download({url,filename}){const id=downloads.length+1;downloads.push({id,url,filename,state:nextState});return id;}
  },
  alarms:{async get(k){return alarms.get(k);},async create(k,v){alarms.set(k,v);},async clear(k){return alarms.delete(k);},onAlarm:event("alarm")},
  action:{async setBadgeText({text}){data.badge=text;}},
  runtime:{getURL:p=>"chrome-extension://fixture/"+p,onStartup:event("startup"),onInstalled:event("installed"),onMessage:event("message")}
 };
 function boot(){
  const env=vm.createContext({chrome,URL,TextEncoder,crypto,Uint8Array,console,Date});
  env.importScripts=(...names)=>{for(const name of names)vm.runInContext(fs.readFileSync(path.join(root,name),"utf8"),env,{filename:name});};
  vm.runInContext(fs.readFileSync(path.join(root,"worker.js"),"utf8"),env,{filename:"worker.js"});
  return {run:code=>vm.runInContext(code,env),idle:()=>vm.runInContext("queue",env)};
 }
 async function message(target){
  return new Promise(resolve=>events.message({target},{url:"chrome-extension://fixture/popup.html"},resolve));
 }
 return {tabs,data,downloads,alarms,reads,events,boot,message,fail:()=>{failAfterDownload=true;},setDownloadState:s=>{nextState=s;}};
}
module.exports={fixture,proposal};
