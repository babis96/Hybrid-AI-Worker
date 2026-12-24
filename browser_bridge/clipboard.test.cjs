const test=require("node:test"),assert=require("node:assert/strict");
const {extract}=require("./parser.js"),{importClipboard}=require("./clipboard.js");
const p=n=>"HW33_PROPOSAL:"+JSON.stringify({task_id:"HW33-"+n,nonce:"SYNTHETIC",revision:1,source_sha256:"a".repeat(64),replacement:"def shipping(cents):\n    return 0"});
test("whole response and duplicate",async()=>{const files=[];assert.equal(await importClipboard(async()=> "intro\n"+p(1)+"\n"+p(1)+"\n"+p(2),async o=>files.push(o),extract),2);assert.equal(files.length,2);assert.equal(files[0].saveAs,false);assert.equal(decodeURIComponent(files[0].url.split(",")[1]),p(1));});
test("reject unrelated clipboard",async()=>{await assert.rejects(importClipboard(async()=> "secret",async()=>assert.fail(),extract));});
test("conflict",()=>assert.throws(()=>extract(p(1)+"\n"+p(1).replace("return 0","return 1"))));
test("invalid identity",()=>assert.deepEqual(extract(p(4)),[]));
test("read denied",async()=>{await assert.rejects(importClipboard(async()=>{throw Error("denied")},async()=>assert.fail(),extract));});
