function restoreReceipts(raw){
 const map=new Map();
 if(raw===undefined)return map;
 if(!raw||typeof raw!=="object"||Array.isArray(raw)||Object.keys(raw).length>3)throw Error("Invalid receipt store");
 for(const [key,value] of Object.entries(raw)){
  if(!/^HW33-[1-3]::SYNTHETIC$/.test(key)||typeof value!=="string"||value.length>4096)throw Error("Invalid receipt");
  map.set(key,value);
 }
 return map;
}
if(typeof module!=="undefined")module.exports={restoreReceipts};
