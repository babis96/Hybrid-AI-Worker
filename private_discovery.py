import tempfile,subprocess,hashlib
from pathlib import Path
from pinned_inventory import inventory
from discovery_repair import listing,validate_config
from discovery_fixture import fixture,inventory_gate
def route(root,deps,approval):
    def prepare(x):
        if x!=approval['input']: raise ValueError('scope')
        inv=inventory(root,x['commit'],x['files'],approval['input']['files'])
        name=x['files'][0]; before=inv[name].decode()
        if hashlib.sha256(inv[name]).hexdigest()!=approval['sha256']: raise ValueError('hash')
        after=before.replace("testDir: 'tests',","testDir: 'tests',\n  testMatch: '**/*.spec.ts',",1)
        validate_config(before,after)
        return {name:after.encode()}
    def check(staged,full):
        with tempfile.TemporaryDirectory() as d:
            w=Path(d)/'work'
            def git(*args):
                subprocess.run(['/usr/bin/git','-C',str(root),'-c','core.hooksPath=/dev/null',*args],check=True,timeout=60,env={'PATH':'/usr/bin:/bin','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_REPLACE_OBJECTS':'1'})
            git('worktree','add','--detach',str(w),approval['input']['commit'])
            try:
                for name,data in staged.items(): (w/name).write_bytes(data)
                expected={p.name for p in (w/'tests').rglob('*.spec.ts')}
                r=listing(w,deps,expected,fixture=fixture() if full else None)
                names=expected if full else expected-{'api.spec.ts','pricing.spec.ts','sandbox.spec.ts'}
                valid=r['status']=='PASS' and set(r['listed_names'])==names and r['listed_files']==len(names) and r['listed_tests']==(92 if full else 100)
                return {'status':'PASS' if valid else 'FAIL','listed_tests':r['listed_tests'],'listed_files':r['listed_files'],'output_sha256':r['output_sha256'],'browser_tests_executed':False}
            finally: git('worktree','remove','--force',str(w))
    return prepare,lambda s:check(s,False),lambda s:check(s,True)
