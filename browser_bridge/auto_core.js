async function copyOnce({click,read,save,extract,seen,wait}){
 const before=await read();
 await click();
 for(let i=0;i<10;i++){
  await wait(150);
  const after=await read();
  if(after===before)continue;
  const proposals=extract(after);
  if(!proposals.length)throw Error("Unexpected clipboard content");
  for(const raw of proposals){
   const p=JSON.parse(raw.slice("HW33_PROPOSAL:".length));
   const key=p.task_id+"::"+p.nonce;
   const canonical=JSON.stringify(Object.fromEntries(Object.keys(p).sort().map(k=>[k,p[k]])));
   if(seen.has(key)&&seen.get(key)!==canonical)throw Error("Conflicting receipt");
   if(!seen.has(key)){await save(raw);seen.set(key,canonical);}
  }
  return proposals.length;
 }
 throw Error("Clipboard did not change");
}
if(typeof module!=="undefined")module.exports={copyOnce};
