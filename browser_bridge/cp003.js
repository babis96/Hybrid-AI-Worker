function cpExtract(text){
 if(typeof text!=="string"||text.length>262144)throw Error("response bound");
 const prefix="CP003_PROPOSAL:", out=new Map();
 for(let pos=0;(pos=text.indexOf(prefix,pos))>=0;){
  let start=pos+prefix.length;pos=start;
  while(start<text.length&&/\s/.test(text[start]))start++;
  if(text[start]!=="[")continue;
  let depth=0,q=false,esc=false,end=start;
  for(;end<text.length&&end-start<65536;end++){
   const c=text[end];
   if(q){if(esc)esc=false;else if(c==="\\")esc=true;else if(c==='"')q=false;continue;}
   if(c==='"')q=true;else if(c==="[")depth++;else if(c==="]"&&--depth===0)break;
  }
  if(depth!==0||end>=text.length||end-start>=65536)continue;
  let a;try{a=JSON.parse(text.slice(start,end+1))}catch{continue}
  pos=end+1;
  if(!Array.isArray(a)||a.length!==1)continue;
  const e=a[0];
  if(!e||Object.keys(e).sort().join(",")!=="before_sha256,nonce,path,replacement"||typeof e.nonce!=="string"||!/^[a-f0-9]{32}$/.test(e.nonce)||typeof e.before_sha256!=="string"||!/^[a-f0-9]{64}$/.test(e.before_sha256)||typeof e.path!=="string"||typeof e.replacement!=="string")continue;
  const raw=prefix+JSON.stringify([Object.fromEntries(Object.keys(e).sort().map(k=>[k,e[k]]))]);
  if(new TextEncoder().encode(raw).length>65536)continue;
  if(out.has(e.nonce)&&out.get(e.nonce)!==raw)throw Error("conflicting nonce");
  out.set(e.nonce,raw);
 }
 return [...out].map(([nonce,raw])=>({nonce,raw}));
}
if(typeof module!=="undefined")module.exports={cpExtract};
