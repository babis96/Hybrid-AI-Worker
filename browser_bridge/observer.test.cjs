const test=require("node:test"),assert=require("node:assert/strict");
const {waitForCopyButton}=require("./observer.js");
function fixture(buttons){let disconnected=false;class O{constructor(cb){this.cb=cb}observe(){}disconnect(){disconnected=true}}const doc={documentElement:{},querySelectorAll:()=>buttons};return {doc,O,disconnected:()=>disconnected}}
const button=()=>({disabled:false,isConnected:true,getClientRects:()=>[1],getAttribute:k=>k==="aria-label"?"Copy response":null});
test("unique stable button",async()=>{const b=button(),f=fixture([b]);assert.equal(await waitForCopyButton(f.doc,f.O,globalThis,2000),b);assert.ok(f.disconnected())});
test("ambiguous buttons fail closed",async()=>{const f=fixture([button(),button()]);await assert.rejects(waitForCopyButton(f.doc,f.O,globalThis,20),/timed out/);assert.ok(f.disconnected())});
test("missing button fails closed",async()=>{const f=fixture([]);await assert.rejects(waitForCopyButton(f.doc,f.O,globalThis,20),/timed out/);assert.ok(f.disconnected())});
