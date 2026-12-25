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
        from certified_node_runner import run as isolated_run
        r = isolated_run(w, ['--test','acceptance.test.mjs'])
        out = r.stdout.encode('utf-8')
        failed=re.findall(r'^not ok \d+ - (.+)$',out.decode('utf-8','replace'),re.M)
        return {'failed_assertions':failed,'status':'PASS' if r.returncode==0 and ('# pass '+str(expected)+'\n').encode() in out else 'FAIL','exit_code':r.returncode,'output_sha256':hashlib.sha256(out).hexdigest(),'evidence_trust':'process-reported'}
