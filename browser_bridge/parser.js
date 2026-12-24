function extract(text){
 if(typeof text!=="string"||text.length>262144)throw Error("response bound");
 const out=new Map(), prefix="HW33_PROPOSAL:";
 let pos=0;
 while((pos=text.indexOf(prefix,pos))!==-1){
  let start=pos+prefix.length;pos=start;
  while(/\s/.test(text[start]||"")&&start<text.length)start++;
  if(text[start]!=="{")continue;
  let depth=0,quoted=false,escaped=false,end=start;
  for(;end<text.length&&end-start<4096;end++){
   const c=text[end];
   if(quoted){if(escaped)escaped=false;else if(c==="\\")escaped=true;else if(c==='"')quoted=false;continue;}
   if(c==='"')quoted=true;else if(c==="{")depth++;else if(c==="}"&&--depth===0)break;
  }
  if(depth!==0||end-start>=4096)continue;
  const raw=text.slice(start,end+1);pos=end+1;
  let p;try{p=JSON.parse(raw)}catch{continue}
  if(!p||Object.keys(p).sort().join(",")!=="nonce,replacement,revision,source_sha256,task_id")continue;
  if(!/^HW33-[1-3]$/.test(p.task_id)||p.nonce!=="SYNTHETIC"||p.revision!==1||typeof p.source_sha256!=="string"||!/^[a-f0-9]{64}$/.test(p.source_sha256)||typeof p.replacement!=="string"||p.replacement.length>512)continue;
  const key=p.task_id+"::"+p.nonce, canonical=JSON.stringify(Object.fromEntries(Object.keys(p).sort().map(k=>[k,p[k]])));
  if(out.has(key)&&out.get(key).canonical!==canonical)throw Error("conflicting proposals");
  out.set(key,{canonical,raw:prefix+raw});
 }
 return [...out.values()].map(x=>x.raw);
}
if(typeof module!=="undefined")module.exports={extract};
