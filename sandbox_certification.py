from linux_reuse_sandbox import run
def certify():
    checks={}
    result=run(b'',b"""
import fs from 'node:fs';
import cp from 'node:child_process';
import net from 'node:net';
const denied=f=>{try{f();return false}catch{return true}};
const socket=net.connect({host:'192.0.2.1',port:80});
const network=await new Promise(resolve=>{socket.on('error',e=>resolve(['ENETUNREACH','EHOSTUNREACH','EPERM','EACCES'].includes(e.code)));socket.on('connect',()=>resolve(false));setTimeout(()=>resolve(false),1000)});
socket.destroy();
console.log(JSON.stringify({read:denied(()=>fs.readFileSync('/etc/passwd')),write:denied(()=>fs.writeFileSync('/work/x','x')),spawn:denied(()=>cp.execFileSync('/bin/sh',['-c','true'])),credentials:!Object.keys(process.env).some(k=>/TOKEN|KEY|SECRET/i.test(k)),network}));
""")
    if result!={k:True for k in ('read','write','spawn','credentials','network')}: raise ValueError('isolation failure')
    checks.update(result)
    for name,harness in [('cpu',b'while(true){}'),('output',b"console.log('x'.repeat(100000))"),('wall',b'await new Promise(r=>setTimeout(r,20000))')]:
        try: run(b'',harness)
        except ValueError: checks[name]=True
        else: raise ValueError('resource probe escaped: '+name)
    return checks
if __name__=='__main__':
    import json
    print(json.dumps(certify(),sort_keys=True))
