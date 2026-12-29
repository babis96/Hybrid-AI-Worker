import shutil,hashlib,subprocess,tempfile,re
try:
    import resource
except ImportError:
    resource = None
from pathlib import Path
def limits():
    resource.setrlimit(resource.RLIMIT_CPU,(20,20))
    resource.setrlimit(resource.RLIMIT_FSIZE,(262144,262144))
    resource.setrlimit(resource.RLIMIT_AS,(2147483648,2147483648))
def check(source,tests,name,test_name,diagnostics=None):
    if any(not re.fullmatch(r'[a-z0-9-]+(?:\.test)?\.mjs',x) for x in (name,test_name)) or name==test_name: raise ValueError('names')
    if any(not isinstance(x,bytes) or len(x)>65536 for x in (source,tests)): raise ValueError('size')
    with tempfile.TemporaryDirectory() as d:
        node=shutil.which('node')
        if not node: raise ValueError('Node missing')
        p=Path(d); (p/name).write_bytes(source); (p/test_name).write_bytes(tests)
        with tempfile.TemporaryFile() as out:
            r=subprocess.run(['prlimit','--cpu=20:20','--fsize=262144:262144','--as=2147483648:2147483648','--','bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--ro-bind',d,'/work','--tmpfs','/tmp','--dev','/dev','--proc','/proc','--ro-bind',str(Path(node).resolve()),'/node','--chdir','/work','/node','--test','--test-reporter=tap',test_name],stdout=out,stderr=subprocess.STDOUT,timeout=45)
            out.seek(0); raw=out.read(262145)
    if len(raw)>262144: raise ValueError('output size')
    if diagnostics is not None: diagnostics(raw.decode(errors='replace')[:24000])
    counts=parse_tap(raw,r.returncode)
    return {'status':'PASS' if counts['fail']==0 else 'FAIL','exit_code':r.returncode,
            'output_sha256':hashlib.sha256(raw).hexdigest(),'executed':counts['tests'],
            'evidence_trust':'process-reported'}

def parse_tap(raw,returncode):
    if not re.search(rb'^TAP version ',raw,re.M): raise ValueError('Node startup failed')
    counts={}
    for name in ('tests','pass','fail','cancelled','skipped','todo'):
        matches=re.findall(rb'^# '+name.encode()+rb' (\d+)\r?$',raw,re.M)
        if len(matches)!=1: raise ValueError('invalid test summary')
        counts[name]=int(matches[0])
    if (counts['tests']!=3 or counts['pass']+counts['fail']!=3 or
            any(counts[k] for k in ('cancelled','skipped','todo'))):
        raise ValueError('incomplete test execution')
    if (returncode==0)!=(counts['fail']==0): raise ValueError('inconsistent test result')
    return counts

def evaluate(source,candidate,tests,name,test_name,diagnostics=None):
    baseline=check(source,tests,name,test_name)
    if baseline['status']!='FAIL' or baseline['executed']!=3: raise ValueError('baseline not demonstrated: '+str(baseline))
    result=check(candidate,tests,name,test_name,diagnostics)
    return {'status':result['status'],'baseline':baseline,'candidate':result}
