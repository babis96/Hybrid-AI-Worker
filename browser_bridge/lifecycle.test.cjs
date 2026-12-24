const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const cp=(nonce,raw)=>"CP003_PROPOSAL:"+JSON.stringify([{nonce:nonce.repeat(32),before_sha256:"b".repeat(64),path:"a.mjs",replacement:raw}]);
const hw="HW33_PROPOSAL:"+JSON.stringify({task_id:"HW33-1",nonce:"SYNTHETIC",revision:1,source_sha256:"a".repeat(64),replacement:"return 0"});
const source=fs.readFileSync(__dirname+'/worker.js','utf8');
function fixture(){
 const state={},downloads=[],events={};let tab={id:1,url:'https://gemini.google.com/app/abc'}, proposals=cp('a','proposal'),next='complete',armed=false;
 const event=k=>({addListener:f=>events[k]=f});
 const chrome={storage:{local:{get:async()=>structuredClone(state),set:async x=>Object.assign(state,structuredClone(x))}},tabs:{get:async id=>{if(id!==tab.id)throw Error('missing');return tab},query:async()=>[tab]},scripting:{executeScript:async()=>[{result:proposals}]},downloads:{download:async x=>{downloads.push({...x,id:downloads.length+1,state:next});return downloads.length},search:async q=>downloads.filter(d=>Object.entries(q).every(([k,v])=>d[k]===v))},alarms:{create:async()=>{armed=true},clear:async()=>{armed=false},onAlarm:event('alarm')},action:{setBadgeText:async()=>{}},runtime:{onStartup:event('startup'),onInstalled:event('installed'),onMessage:event('message'),getURL:x=>'extension://'+x}};
 let ctx;function restart(){ctx=vm.createContext({chrome,URL,encodeURIComponent,TextEncoder,importScripts:(...names)=>names.forEach(n=>vm.runInContext(fs.readFileSync(__dirname+'/'+n,'utf8'),ctx))});vm.runInContext(source,ctx);}
 restart();return {state,downloads,events,restart,changeTab:()=>tab={...tab,id:2},setNext:x=>next=x,proposals:x=>proposals=x,armed:()=>armed,poll:()=>vm.runInContext('serial(poll)',ctx),send:target=>new Promise(resolve=>events.message({target},{url:'extension://popup.html'},resolve))};
}
test('arm stop and dedup',async()=>{const f=fixture();assert.equal((await f.send('hw-native-trial')).armed,true);await f.poll();assert.equal(f.downloads.length,1);await f.send('hw-stop');f.proposals(cp('b','other'));await f.poll();assert.equal(f.downloads.length,1);assert.equal(f.armed(),false)});
test('restart and changed tab',async()=>{const f=fixture();await f.send('hw-native-trial');f.changeTab();f.restart();await f.events.startup();f.proposals(cp('b','other'));await f.poll();assert.equal(f.state.hwArm.tabId,2);assert.equal(f.downloads.length,2)});
test('interrupted retry',async()=>{const f=fixture();f.setNext('interrupted');await f.send('hw-native-trial');f.setNext('complete');await f.poll();assert.equal(f.downloads.length,2);assert.equal(f.state.cpReceipts['a'.repeat(32)].done,true)});
test('recover download without persisted id',async()=>{const f=fixture();await f.send('hw-native-trial');delete f.state.cpReceipts['a'.repeat(32)].id;f.state.cpReceipts['a'.repeat(32)].done=false;f.restart();await f.poll();assert.equal(f.downloads.length,1);assert.equal(f.state.cpReceipts['a'.repeat(32)].done,true)});

test('mixed real parsers and dedup',async()=>{const f=fixture();f.proposals(cp('a','proposal')+'\n'+hw);assert.equal((await f.send('hw-native-trial')).armed,true);await f.poll();assert.equal(f.downloads.length,2);assert.ok(f.state.cpReceipts['HW33-1::SYNTHETIC'].done);assert.ok(f.state.cpReceipts['a'.repeat(32)].done)});
