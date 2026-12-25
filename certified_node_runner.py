"""Fail-closed Node process isolation; process output is not certification."""
import os, subprocess, tempfile, signal
from pathlib import Path
from linux_reuse_sandbox import run as isolation_probe

def run(root, args, timeout=15):
    return _run(root,args,timeout,False)

def run_python(root,args,timeout=15):
    return _run(root,args,timeout,True)

def _run(root, args, timeout, python):
    evidence = isolation_probe(b'', _kernel_test=True)
    if type(evidence) is not dict or set(evidence) != {'landlock','seccomp','no_new_privs','positive_read'} or any(v is not True for v in evidence.values()):
        raise ValueError('kernel isolation evidence mismatch')
    root = Path(root).resolve(strict=True)
    node = Path('/usr/bin/python3' if python else '/usr/bin/node').resolve(strict=True)
    if not node.is_relative_to('/usr'):
        raise ValueError('node location')
    with tempfile.TemporaryDirectory() as td:
        launcher = Path(td)/'launcher.py'
        launcher.write_bytes(Path(__file__).with_name('kernel_launcher.py').read_bytes())
        cmd = ['/usr/bin/prlimit','--cpu=10:11','--as=4294967296:4294967296','--fsize=131072:131072','--core=0:0','--nofile=64:64','--','/usr/bin/bwrap','--unshare-all','--die-with-parent','--new-session','--cap-drop','ALL','--clearenv','--ro-bind','/usr','/usr']
        for p in ('/lib','/lib64','/bin'):
            if Path(p).exists(): cmd += ['--ro-bind',p,p]
        cmd += ['--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',str(root),'/work','--ro-bind',str(launcher),'/trusted-launcher.py','--chdir','/work','--setenv','HOME','/tmp','/usr/bin/python3','-I','-B','/trusted-launcher.py',str(node),*(['-I','-B'] if python else ['--max-old-space-size=128']),*args]
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            proc = subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err,env={'PATH':'/usr/bin:/bin'},start_new_session=True)
            try: code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
                raise ValueError('sandbox timeout')
            out.seek(0)
            data = out.read(131073)
            err.seek(0)
            diagnostics = err.read(131073)
            if len(data)>131072 or len(diagnostics)>131072: raise ValueError('output limit')
            return subprocess.CompletedProcess(cmd,code,data.decode('utf-8','replace'),diagnostics.decode('utf-8','replace'))
