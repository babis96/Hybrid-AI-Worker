chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(m?.target!=="hw-offscreen"||s.id!==chrome.runtime.id)return;
 navigator.clipboard.readText().then(value=>reply({value}),e=>reply({error:"Clipboard unavailable: "+e.name+": "+e.message}));
 return true;
});