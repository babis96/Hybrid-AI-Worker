chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(m?.target!=="hw-offscreen"||s.id!==chrome.runtime.id)return;
 navigator.clipboard.readText().then(value=>reply({value}),()=>reply({error:"Clipboard unavailable"}));
 return true;
});