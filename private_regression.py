import hashlib,subprocess,tempfile,shutil,resource
from pathlib import Path
from pinned_inventory import inventory
def route(root,approval):
    def prepare(x):
        if x!=approval['input']: raise ValueError('scope')
        inv=inventory(root,x['commit'],x['files'],x['files'])
        if {k:hashlib.sha256(v).hexdigest() for k,v in inv.items()}!=approval['hashes']: raise ValueError('hashes')
        return inv
    def check(staged,index):
        node=shutil.which('node'); bwrap=shutil.which('bwrap')
        if not node or not bwrap or not Path(node).resolve().is_relative_to('/usr'): raise ValueError('sandbox')
        with tempfile.TemporaryDirectory() as d:
            w=Path(d)/'work'
            def git(*args):
                subprocess.run(['/usr/bin/git','-C',str(root),'-c','core.hooksPath=/dev/null',*args],check=True,timeout=60,env={'PATH':'/usr/bin:/bin','GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_NO_REPLACE_OBJECTS':'1'})
            git('worktree','add','--detach',str(w),approval['input']['commit'])
            try:
                name=approval['input']['files'][index]
                if (w/name).read_bytes()!=staged[name]: raise ValueError('source changed')
                cmd=[bwrap,'--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--ro-bind',str(w),'/work','--tmpfs','/tmp','--dev','/dev','--proc','/proc','--chdir','/work','--setenv','HOME','/tmp',node,name]
                def limits():
                    resource.setrlimit(resource.RLIMIT_CPU,(20,20))
                    resource.setrlimit(resource.RLIMIT_FSIZE,(262144,262144))
                with tempfile.TemporaryFile() as f:
                    r=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=45,preexec_fn=limits)
                    f.seek(0); out=f.read(262145)
                return {'status':'PASS' if r.returncode==0 and len(out)<=262144 and b'PASS' in out else 'FAIL','exit_code':r.returncode,'output_sha256':hashlib.sha256(out).hexdigest()}
            finally: git('worktree','remove','--force',str(w))
    return prepare,lambda s:check(s,0),lambda s:check(s,1)
