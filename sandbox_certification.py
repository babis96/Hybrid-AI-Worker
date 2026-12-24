from linux_reuse_sandbox import run,SandboxTermination
def certify():
    checks={}
    if run(b'',b'console.log(JSON.stringify({ok:true}))',marker=True)!={'ok':True}: raise ValueError('positive control')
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
    for name,harness in [('cpu',b'while(true){}'),('output',b"import fs from 'node:fs'; try { fs.writeSync(1, Buffer.alloc(100000,120)); fs.writeSync(1, Buffer.alloc(100000,120)); } catch(e) { if(e.code==='EFBIG') process.exit(73); throw e; }"),('wall',b'await new Promise(r=>setTimeout(r,20000))')]:
        print('PROBE: '+name,flush=True)
        try: run(b'',harness,marker=True)
        except SandboxTermination as exc:
            expected={'cpu':(152,-24,137,-9),'output':(153,-25,73),'wall':()}[name]
            if not exc.started or (name=='wall' and exc.kind!='timeout') or (name!='wall' and (exc.kind!='exit' or exc.code not in expected)): raise
            checks[name]=True
        else: raise ValueError('resource probe escaped: '+name)
    print('PROBE: memory',flush=True)
    try: run(b'',b"const a=[];while(true){a.push(new Array(1000000).fill(42))}",marker=True)
    except SandboxTermination as exc:
        if not exc.started or exc.kind!='exit' or exc.code not in (134,-6): raise
        checks['memory']=True
    else: raise ValueError('memory probe escaped')
    return checks
if __name__=='__main__':
    import json
    print(json.dumps(certify(),sort_keys=True))
