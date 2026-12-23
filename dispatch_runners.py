import os,resource,subprocess,tempfile,shutil,re
from pathlib import Path
def run(suite,inventory,deps=None):
    if suite not in ('python','node','playwright'): raise ValueError('suite')
    bwrap=shutil.which('bwrap')
    if not bwrap: raise ValueError('sandbox unavailable')
    with tempfile.TemporaryDirectory() as d:
        w=Path(d)
        for name,data in inventory.items():
            if not re.fullmatch(r'[a-zA-Z0-9_.-]+',name) or name in ('.','..') or len(data)>65536: raise ValueError('file')
            (w/name).write_bytes(data)
        cmd=[bwrap,'--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',d,'/work','--chdir','/work','--setenv','HOME','/tmp','--setenv','PATH','/usr/bin:/bin']
        if suite=='python': args=['/usr/bin/python3','-B','-m','unittest','-v','test_value']
        else:
            node=shutil.which('node')
            if not node or not Path(node).resolve().is_relative_to('/usr'): raise ValueError('node unavailable')
            if suite=='node': args=[node,'--test','value.test.cjs']
            else:
                deps=Path(deps).resolve()
                if not (deps/'@playwright/test/cli.js').is_file(): raise ValueError('dependencies')
                (w/'node_modules').mkdir()
                cmd+=['--ro-bind',str(deps),'/work/node_modules']
                args=[node,'/work/node_modules/@playwright/test/cli.js','test','--list','--reporter=list','--output=/tmp/results']
        def limits():
            resource.setrlimit(resource.RLIMIT_CPU,(20,20))
            resource.setrlimit(resource.RLIMIT_FSIZE,(262144,262144))
        with tempfile.TemporaryFile() as f:
            r=subprocess.run(cmd+args,stdout=f,stderr=subprocess.STDOUT,timeout=45,env={'PATH':os.defpath},preexec_fn=limits)
            f.seek(0); data=f.read(262145)
        if len(data)>262144: raise ValueError('output limit')
        pattern={'python':rb'Ran 1 test\b','node':rb'# pass 1\b','playwright':rb'Total: 1 test in 1 file'}[suite]
        return {'status':'PASS' if r.returncode==0 and re.search(pattern,data) else 'FAIL','exit_code':r.returncode,'mode':'listing' if suite=='playwright' else 'execution','output_sha256':__import__('hashlib').sha256(data).hexdigest()}
