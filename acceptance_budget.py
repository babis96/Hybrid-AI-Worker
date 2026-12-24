CHECKS = r"""
import test from 'node:test';
import assert from 'node:assert/strict';
import {installFixtureBrowserGuard} from './subject.mjs';
async function simulate(sizes,bytes){
 let handler; const outcomes=[];
 const ctx={routeWebSocket:async()=>{},route:async(_,h)=>{handler=h}};
 await installFixtureBrowserGuard(ctx,'http://127.0.0.1:8080',{requests:10,bytes});
 for(const size of sizes){
  await handler({request:()=>({url:()=> 'http://127.0.0.1:8080/a',method:()=> 'GET'}),fetch:async()=>({status:()=>200,body:async()=>Buffer.alloc(size),dispose:async()=>{}}),abort:async()=>{outcomes.push('blocked')},fulfill:async()=>{outcomes.push('allowed')}});
 }
 return outcomes;
}
test('oversized response blocks subsequent empty response',async()=>assert.deepEqual(await simulate([6,0],5),['blocked','blocked']));
test('within budget remains allowed',async()=>assert.deepEqual(await simulate([2,2],5),['allowed','allowed']));
test('oversized response blocked',async()=>assert.deepEqual(await simulate([6],5),['blocked']));
"""
