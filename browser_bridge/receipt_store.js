"use strict";
const RECEIPT_LIMIT=2048;
function validReceiptKey(key){
 return typeof key==="string"&&(/^[a-f0-9]{32}$/.test(key)||/^HW33-[1-3]::SYNTHETIC$/.test(key));
}
async function receiptHash(raw){
 const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(raw));
 return [...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,"0")).join("");
}
async function loadReceiptStore(current,legacy,hash=receiptHash){
 if(current!==undefined){
  if(!current||typeof current!=="object"||Array.isArray(current)||Object.keys(current).length>RECEIPT_LIMIT)throw Error("Invalid receipt store");
  for(const [key,r] of Object.entries(current)){
   if(!validReceiptKey(key)||!r||!/^[a-f0-9]{64}$/.test(r.hash)||typeof r.done!=="boolean"||
      (r.id!==undefined&&(!Number.isInteger(r.id)||r.id<0)))throw Error("Invalid receipt");
  }
  return {...current};
 }
 const result={};
 if(legacy===undefined)return result;
 if(!legacy||typeof legacy!=="object"||Array.isArray(legacy)||Object.keys(legacy).length>RECEIPT_LIMIT)throw Error("Invalid legacy receipts");
 for(const [key,r] of Object.entries(legacy)){
  if(!validReceiptKey(key)||!r||typeof r.raw!=="string"||new TextEncoder().encode(r.raw).length>65536||
     typeof r.done!=="boolean"||(r.id!==undefined&&(!Number.isInteger(r.id)||r.id<0)))throw Error("Invalid legacy receipt");
  result[key]={hash:await hash(r.raw),done:r.done,...(r.id===undefined?{}:{id:r.id})};
 }
 return result;
}
function reserveReceipt(store,key,hash){
 if(!validReceiptKey(key)||!/^[a-f0-9]{64}$/.test(hash))throw Error("Invalid receipt");
 const old=store[key];
 if(old){if(old.hash!==hash)throw Error("Conflicting nonce");return old;}
 if(Object.keys(store).length>=RECEIPT_LIMIT)throw Error("Receipt store full");
 return store[key]={hash,done:false};
}
if(typeof module!=="undefined")module.exports={RECEIPT_LIMIT,validReceiptKey,receiptHash,loadReceiptStore,reserveReceipt};
