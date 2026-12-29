"use strict";
const test=require("node:test"),assert=require("node:assert/strict");
const {fixture,proposal}=require("./worker_test_harness.cjs");
const hw="HW33_PROPOSAL:"+JSON.stringify({task_id:"HW33-1",nonce:"SYNTHETIC",revision:1,source_sha256:"a".repeat(64),replacement:"return 0"});
test("legacy arm migrates and Stop removes the alarm",async()=>{
 const f=fixture(1);f.data.hwArm={enabled:true,tabId:1,url:f.tabs[0].url};
 const w=f.boot();await w.idle();await w.run("poll()");
 assert.equal(f.data.hwArm.conversations.length,1);
 assert.equal(f.downloads.length,1);
 await f.message("hw-stop");f.tabs[0].text=proposal(2);await w.run("poll()");
 assert.equal(f.downloads.length,1);assert.equal(f.alarms.size,0);
});
test("restart rebinds a uniquely matching tab",async()=>{
 const f=fixture(1);let w=f.boot();await w.idle();
 await f.message("hw-native-trial");
 f.tabs[0].id=2;f.tabs[0].text=proposal(2);
 w=f.boot();await w.idle();await w.run("recover()");
 assert.equal(f.data.hwArm.conversations[0].tabId,2);
 assert.equal(f.downloads.length,2);
});
test("interrupted downloads are retried",async()=>{
 const f=fixture(1);f.setDownloadState("interrupted");
 const w=f.boot();await w.idle();await f.message("hw-native-trial");
 f.setDownloadState("complete");await w.run("poll()");
 assert.equal(f.downloads.length,2);
 assert.equal(f.data.hwReceiptsV2["1".padStart(32,"0")].done,true);
});
test("legacy receipt payloads migrate without storing source text",async()=>{
 const f=fixture(1),key="a".repeat(32);
 f.data.cpReceipts={[key]:{raw:proposal(1),done:true,id:4}};
 const w=f.boot();await w.idle();await w.run("getReceipts()");
 assert.equal(f.data.cpReceipts,undefined);
 assert.ok(f.data.hwReceiptsV2[key].done);
 assert.equal(f.data.hwReceiptsV2[key].raw,undefined);
});
test("mixed parsers retain separate durable receipts",async()=>{
 const f=fixture(1);f.tabs[0].text=proposal(1)+"\n"+hw;
 const w=f.boot();await w.idle();await f.message("hw-native-trial");await w.run("poll()");
 assert.equal(f.downloads.length,2);
 assert.ok(f.data.hwReceiptsV2["HW33-1::SYNTHETIC"].done);
 assert.ok(f.data.hwReceiptsV2["1".padStart(32,"0")].done);
});
