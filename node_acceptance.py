import re,json,subprocess,tempfile,shutil,hashlib,resource
from pathlib import Path
def run(staged,checks,expected=3):
    if len(staged)!=1: raise ValueError('single module required')
    name,data=next(iter(staged.items()))
    if not name.endswith('.mjs') or len(data)>65536: raise ValueError('module')
    node=shutil.which('node'); bwrap=shutil.which('bwrap')
    if not node or not bwrap or not Path(node).resolve().is_relative_to('/usr'): raise ValueError('sandbox unavailable')
    with tempfile.TemporaryDirectory() as d:
        w=Path(d); (w/'subject.mjs').write_bytes(data); (w/'acceptance.test.mjs').write_text(checks)
        cmd=[bwrap,'--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--ro-bind',d,'/work','--tmpfs','/tmp','--dev','/dev','--proc','/proc','--chdir','/work','--setenv','HOME','/tmp',node,'--test','acceptance.test.mjs']
        def limits():
            resource.setrlimit(resource.RLIMIT_CPU,(10,10))
            resource.setrlimit(resource.RLIMIT_FSIZE,(131072,131072))
        with tempfile.TemporaryFile() as f:
            r=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=30,preexec_fn=limits)
            f.seek(0); out=f.read(131073)
        if len(out)>131072: raise ValueError('output limit')
        failed=re.findall(r'^not ok \d+ - (.+)'PASS' if r.returncode==0 and ('# pass '+str(expected)+'\n').encode() in out else 'FAIL','exit_code':r.returncode,'output_sha256':hashlib.sha256(out).hexdigest(),'evidence_trust':'process-reported'}
,out.decode('utf-8','replace'),re.M)
        return {'failed_assertions':failed,'status':'PASS' if r.returncode==0 and ('# pass '+str(expected)+'\n').encode() in out else 'FAIL','exit_code':r.returncode,'output_sha256':hashlib.sha256(out).hexdigest(),'evidence_trust':'process-reported'}
