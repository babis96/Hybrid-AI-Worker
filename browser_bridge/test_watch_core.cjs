"use strict";
globalThis.crypto??=require("node:crypto").webcrypto;
const test=require("node:test");
const assert=require("node:assert/strict");
const {MAX_WATCHES,geminiUrl,armState,addWatch,planPoll,scanPage}=require("./watch_core.js");
const {cpExtract}=require("./cp003.js");
const {extract}=require("./parser.js");
const {RECEIPT_LIMIT,loadReceiptStore,reserveReceipt,receiptHash}=require("./receipt_store.js");
const url=i=>"https://gemini.google.com/app/chat"+i;
const tab=i=>({id:i,url:url(i)});
function proposal(i,body="new"){
 const e={before_sha256:"a".repeat(64),nonce:i.toString(16).padStart(32,"0"),path:"module.mjs",replacement:body};
 return "CP003_PROPOSAL:"+JSON.stringify([e]);
}
function parse(part){
 const out=cpExtract(part);
 for(const raw of extract(part)){
  const p=JSON.parse(raw.slice("HW33_PROPOSAL:".length));
  out.push({nonce:p.task_id+"::"+p.nonce,raw:JSON.stringify(Object.fromEntries(Object.keys(p).sort().map(k=>[k,p[k]])))});
 }
 return out;
}
test("exact Gemini origin, path and explicit conversation",()=>{
 assert.equal(geminiUrl(url(2)+"?x=1#fragment"),url(2));
 for(const u of ["https://gemini.google.com.evil.test/app/a","http://gemini.google.com/app/a","https://user@gemini.google.com/app/a","https://gemini.google.com/settings","https://gemini.google.com:444/app/a"])assert.equal(geminiUrl(u),null);
 assert.throws(()=>addWatch(undefined,{id:1,url:"https://gemini.google.com/app"}));
 assert.equal(armState({enabled:true,tabId:1,url:url(1)}).conversations.length,1);
});
test("100 conversations rotate across polls and survive serialized restarts",()=>{
 let arm;
 const tabs=Array.from({length:100},(_,i)=>tab(i));
 for(const t of tabs)arm=addWatch(arm,t);
 const seen=new Set();
 for(let i=0;i<13;i++){
  const p=planPoll(JSON.parse(JSON.stringify(arm)),tabs);
  assert.equal(p.waiting,0);
  for(const t of p.selected)seen.add(t.url);
  arm=p.state;
 }
 assert.equal(seen.size,100);
 for(let i=100;i<MAX_WATCHES;i++)arm=addWatch(arm,tab(i));
 assert.throws(()=>addWatch(arm,tab(MAX_WATCHES)));
 assert.equal(addWatch(arm,{id:900,url:url(0)}).conversations[0].tabId,900);
});
test("closed, duplicate and navigated tabs never get read",()=>{
 let arm=addWatch(undefined,tab(1));arm=addWatch(arm,tab(2));arm=addWatch(arm,tab(3));
 const p=planPoll(arm,[{id:1,url:url(9)},{id:10,url:url(1)},{id:11,url:url(1)},{id:20,url:url(2)}],8);
 assert.deepEqual(p.selected,[{url:url(2),tabId:20}]);
 assert.equal(p.waiting,2);
 const q=planPoll(p.state,[{id:1,url:url(1)},{id:10,url:url(1)}],8);
 assert.equal(q.selected[0].tabId,1);
});
test("long pages, overlapping chunks and conflicting nonces",()=>{
 const page="x".repeat(262130)+proposal(1,"a".repeat(4000))+"x".repeat(300000)+proposal(2);
 assert.equal(scanPage(page,parse).length,2);
 assert.throws(()=>scanPage(proposal(1)+"x".repeat(400000)+proposal(1,"different"),parse),/Conflicting/);
 assert.throws(()=>scanPage("x".repeat(8*1024*1024+1),parse));
});
test("100 receipts, migration, conflicts and full store",async()=>{
 const raw=proposal(1);
 const hash=await receiptHash(raw);
 const store=await loadReceiptStore(undefined,{["1".padStart(32,"0")]:{raw,done:true,id:3}});
 assert.equal(store["1".padStart(32,"0")].hash,hash);
 assert.equal(store["1".padStart(32,"0")].done,true);
 for(let i=1;i<=100;i++)reserveReceipt(store,i.toString(16).padStart(32,"0"),hash);
 assert.throws(()=>reserveReceipt(store,"1".padStart(32,"0"),"b".repeat(64)),/Conflicting/);
 for(let i=101;i<=RECEIPT_LIMIT;i++)reserveReceipt(store,i.toString(16).padStart(32,"0"),hash);
 assert.throws(()=>reserveReceipt(store,(RECEIPT_LIMIT+1).toString(16).padStart(32,"0"),hash),/full/);
 assert.deepEqual(await loadReceiptStore(JSON.parse(JSON.stringify(store))),store);
 await assert.rejects(loadReceiptStore({bad:{hash,done:true}}));
});
