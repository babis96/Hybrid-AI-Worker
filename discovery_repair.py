import re,subprocess,tempfile,shutil,hashlib,os,resource
from pathlib import Path
def validate_config(before,after):
    expected=before.replace("testDir: 'tests',","testDir: 'tests',\n  testMatch: '**/*.spec.ts',",1)
    if expected==before or after!=expected: raise ValueError('only discovery selector change allowed')
def listing(work,deps,expected_files,fixture=None):
    work=Path(work).resolve(); deps=Path(deps).resolve()
    if not (deps/'@playwright/test/cli.js').is_file(): raise ValueError('missing dependencies')
    if not expected_files: raise ValueError('empty inventory')
    bwrap=shutil.which('bwrap'); node=shutil.which('node')
    if not bwrap or not node or not Path(node).resolve().is_relative_to('/usr'): raise ValueError('sandbox unavailable')
    (work/'node_modules').mkdir(exist_ok=True)
    if fixture is not None:
        import json
        (work/'hw-discovery-fixture.json').write_text(json.dumps(fixture))
    cmd=[bwrap,'--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',str(work),'/work','--ro-bind',str(deps),'/work/node_modules','--chdir','/work','--setenv','HOME','/tmp','--setenv','QA_PILOT_RUN_DIR','/tmp/qa-run',node,'/work/node_modules/@playwright/test/cli.js','test','--list','--reporter=list','--output=/tmp/qa-run/test-results']
    if fixture is not None: cmd[cmd.index(node):cmd.index(node)]=['--setenv','QA_SITES','/work/hw-discovery-fixture.json']
    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE,(262144,262144))
        resource.setrlimit(resource.RLIMIT_CPU,(20,20))
        resource.setrlimit(resource.RLIMIT_AS,(2147483648,2147483648))
    with tempfile.TemporaryFile() as f:
        r=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=45,env={'PATH':os.defpath},preexec_fn=limits)
        f.seek(0); data=f.read(262145)
    if len(data)>262144: raise ValueError('output limit')
    totals=re.findall(rb'Total: (\d+) tests? in (\d+) files?',data)
    names=set(re.findall(r'^\s*\[[^\]]+\]\s+›\s+([^\n]+?\.spec\.ts):\d+:\d+',data.decode('utf-8','replace'),re.M))
    return {'status':'PASS' if r.returncode==0 and len(totals)==1 and int(totals[0][0])>0 and b'TAP version' not in data else 'FAIL','exit_code':r.returncode,'listed_tests':int(totals[0][0]) if len(totals)==1 else 0,'listed_files':int(totals[0][1]) if len(totals)==1 else 0,'listed_names':sorted(names),'expected_source_files':len(expected_files),'output_sha256':hashlib.sha256(data).hexdigest(),'diagnostic':data[:2048].decode('utf-8','replace') if r.returncode else ''}
