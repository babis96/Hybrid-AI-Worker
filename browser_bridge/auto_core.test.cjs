const test=require("node:test"),assert=require("node:assert/strict");
const {copyOnce}=require("./auto_core.js"),{extract}=require("./parser.js");
const raw="HW33_PROPOSAL:"+JSON.stringify({task_id:"HW33-1",nonce:"SYNTHETIC",revision:1,source_sha256:"a".repeat(64),replacement:"return 0"});
function fixture(seen=new Map()){let value="old",saved=[];return {saved,seen,extract,read:async()=>value,click:async()=>{value=raw},save:async x=>saved.push(x),wait:async()=>{}}}
test("copy and dedup",async()=>{const f=fixture();await copyOnce(f);assert.equal(f.saved.length,1);const g=fixture(f.seen);await copyOnce(g);assert.equal(g.saved.length,0)});
test("unchanged clipboard stops",async()=>{const f=fixture();f.click=async()=>{};await assert.rejects(copyOnce(f),/did not change/);assert.equal(f.saved.length,0)});
test("conflicting receipt stops",async()=>{const f=fixture(new Map([["HW33-1::SYNTHETIC","different"]]));await assert.rejects(copyOnce(f),/Conflicting/);assert.equal(f.saved.length,0)});
