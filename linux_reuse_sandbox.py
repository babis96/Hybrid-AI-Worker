import os,shutil,subprocess,tempfile,json,signal
from pathlib import Path
from permission_reuse import CASES,valid

class SandboxTermination(ValueError):
    def __init__(self,kind,code=None,started=False):
        super().__init__(f'{kind}: code={code}, started={started}')
        self.kind,self.code,self.started=kind,code,started

def run(raw,harness=None,marker=False,*,_kernel_test=False):
    if _kernel_test and (raw or harness is not None): raise ValueError('fixed trusted probe only')
    bwrap=shutil.which('bwrap')
    node=shutil.which('node')
    if not bwrap or not node: raise ValueError('sandbox unavailable')
    node=Path(node).resolve()
    if not node.is_relative_to('/usr'): raise ValueError('unsupported node location')
    harness=harness if harness is not None else Path(__file__).with_name('permission_contract.mjs').read_bytes()
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'candidate.mjs').write_bytes(raw)
        (p/'launcher.py').write_bytes(Path(__file__).with_name('kernel_launcher.py').read_bytes())
        (p/'inheritance.py').write_bytes(Path(__file__).with_name('kernel_inheritance_probe.py').read_bytes())
        (p/'probe.mjs').write_bytes((b"console.log('SANDBOX_STARTED');\n" if marker else b'')+harness)
        args=['/usr/bin/prlimit','--cpu=3:4','--fsize=8192:8192','--core=0:0','--nofile=64:64','--as=4294967296:4294967296','--',bwrap,'--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL','--clearenv','--ro-bind','/usr','/usr']
        for name in ('/lib','/lib64','/bin'):
            if Path(name).exists(): args+=['--ro-bind',name,name]
        args+=['--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',td,'/work','--chdir','/work','--setenv','HOME','/tmp','/usr/bin/python3','-I','-B','/work/launcher.py',str(node),'--max-old-space-size=128','--permission','--allow-fs-read=/work','/work/probe.mjs']
        if _kernel_test:
            args=args[:args.index('/work/launcher.py')+1]+['/usr/bin/python3','-I','-B','/work/inheritance.py']
        with tempfile.TemporaryFile() as out:
            proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin'},start_new_session=True)
            try: code=proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL); proc.wait(); out.seek(0); raise SandboxTermination('timeout',proc.returncode,out.read(16)==b'SANDBOX_STARTED\n')
            out.seek(0)
            data=out.read(8193)
            started=data.startswith(b'SANDBOX_STARTED\n')
            if code or len(data)>8192: raise SandboxTermination('exit',code,started)
            if marker:
                if not started: raise ValueError('missing start marker')
                data=data[16:]
            return json.loads(data)

def probe(raw):
    result=run(raw)
    if not valid(result): raise ValueError('invalid contract output')
    return result
