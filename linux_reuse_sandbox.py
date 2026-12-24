import os,shutil,subprocess,tempfile,json,signal
from pathlib import Path
from permission_reuse import CASES,valid

def run(raw,harness=None):
    bwrap=shutil.which('bwrap')
    node=shutil.which('node')
    if not bwrap or not node: raise ValueError('sandbox unavailable')
    node=Path(node).resolve()
    if not node.is_relative_to('/usr'): raise ValueError('unsupported node location')
    harness=harness if harness is not None else Path(__file__).with_name('permission_contract.mjs').read_bytes()
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'candidate.mjs').write_bytes(raw)
        (p/'probe.mjs').write_bytes(harness)
        args=['/usr/bin/prlimit','--cpu=3:4','--fsize=8192:8192','--core=0:0','--nofile=64:64','--as=4294967296:4294967296','--',bwrap,'--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL','--clearenv','--ro-bind','/usr','/usr']
        for name in ('/lib','/lib64','/bin'):
            if Path(name).exists(): args+=['--ro-bind',name,name]
        args+=['--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',td,'/work','--chdir','/work','--setenv','HOME','/tmp',str(node),'--max-old-space-size=128','--permission','--allow-fs-read=/work','/work/probe.mjs']
        with tempfile.TemporaryFile() as out:
            proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.DEVNULL,env={'PATH':'/usr/bin:/bin'},start_new_session=True)
            try: code=proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL); proc.wait(); raise ValueError('sandbox timeout')
            if code or out.tell()>8192: raise ValueError('sandbox failed')
            out.seek(0)
            return json.load(out)

def probe(raw):
    result=run(raw)
    if not valid(result): raise ValueError('invalid contract output')
    return result
