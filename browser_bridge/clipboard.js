async function importClipboard(read,download,extract){
 const raw=await read();
 const proposals=extract(raw);
 if(!proposals.length)throw Error("No valid HW33 proposal");
 for(const proposal of proposals){
  if(new TextEncoder().encode(proposal).length>4096)throw Error("Proposal too large");
  await download({url:"data:text/plain;charset=utf-8,"+encodeURIComponent(proposal),filename:"hw33-proposal.txt",saveAs:false,conflictAction:"uniquify"});
 }
 return proposals.length;
}
if(typeof module!=="undefined")module.exports={importClipboard};
