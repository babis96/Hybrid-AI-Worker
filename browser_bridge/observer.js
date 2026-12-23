function waitForCopyButton(doc,Observer,clock,limit=120000,exclude=new Set()){
 return new Promise((resolve,reject)=>{
  let observer,timer,stable,last,done=false;
  function finish(error,button){if(done)return;done=true;observer?.disconnect();clock.clearTimeout(timer);clock.clearTimeout(stable);error?reject(error):resolve(button);}
  function scan(){
   const buttons=[...doc.querySelectorAll("button")].filter(b=>!exclude.has(b)&&!b.disabled&&b.getClientRects().length&&/^copy response$/i.test((b.getAttribute("aria-label")||b.getAttribute("title")||"").trim()));
   if(buttons.length!==1){last=null;clock.clearTimeout(stable);return;}
   if(last===buttons[0])return;
   last=buttons[0];clock.clearTimeout(stable);
   stable=clock.setTimeout(()=>{if(last?.isConnected&&!last.disabled)finish(null,last);else scan();},1500);
  }
  observer=new Observer(scan);observer.observe(doc.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:["disabled","aria-label","title"]});
  timer=clock.setTimeout(()=>finish(Error("Copy observation timed out")),limit);scan();
 });
}
if(typeof module!=="undefined")module.exports={waitForCopyButton};
