import json,hashlib,sys,time,subprocess,os,fcntl
from pathlib import Path
from oauth_transport import private_dir,private_read,private_write
from parallel_backlog import ParallelBacklog
from parallel_consumer import run_scheduled
from cp_runner import evaluate
from generic_gemini import generate
from shared_budget import reserve
def digest(b): return hashlib.sha256(b).hexdigest()
def main():
    root=Path(sys.argv[1]).resolve(); p=private_dir()
    with open(p/'cp.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(root,p)
def run(root,p):
    cfg=json.loads(private_read(p/'cp-config.json'))
    if subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()!=cfg['commit']: raise ValueError('wrong checkout')
    q=ParallelBacklog(p/'parallel.db')
    tasks=cfg['tasks']
    if set(tasks)!= {'scheduled','free-api'}: raise ValueError('lanes')
    def load(t):
        def read(path):
            if not isinstance(path,str) or path.startswith('/') or '..' in path.split('/'): raise ValueError('path')
            return subprocess.check_output(['git','-C',str(root),'show',cfg['commit']+':'+path])
        return read(t['path']),read(t['test'])
    def payload(t):
        source,tests=load(t)
        return {'objective':t['objective'],'files':[{'path':t['path'],'before_sha256':digest(source),'source':source.decode()}],'acceptance_tests':tests.decode()}
    for lane,t in tasks.items():
        q.add_task(t['id'],{'lane':lane,'repository':cfg['repository'],'files':[t['path']],'task':t})
    if input('Confirm free tier, billing disabled and private source disclosure (NO BILLING): ')!='NO BILLING': raise ValueError('consent')
    key=private_read(p/'gemini.key').strip()
    def consume(t,raw):
        source,tests=load(t)
        def unique(pairs):
            d=dict(pairs)
            if len(d)!=len(pairs): raise ValueError('duplicate key')
            return d
        edits=json.loads(raw,object_pairs_hook=unique)
        if not isinstance(edits,list) or len(edits)!=1: raise ValueError('one edit')
        e=edits[0]
        if set(e)!= {'path','before_sha256','replacement'} or e['path']!=t['path'] or e['before_sha256']!=digest(source): raise ValueError('scope')
        candidate=e['replacement'].encode()
        r=evaluate(source,candidate,tests,Path(t['path']).name,Path(t['test']).name)
        if r['status']=='PASS': private_write(p/(t['id']+'.candidate.json'),json.dumps(e))
        return r
    def scheduled(row):
        t=row['task']; deadline=time.monotonic()+360
        path=p/(t['id']+'.proposal.json')
        while time.monotonic()<deadline:
            if path.exists(): return consume(t,private_read(path))
            downloads=Path(cfg['downloads'])
            for f in downloads.glob('cp003-proposal*.txt'):
                if f.is_symlink() or not f.is_file() or f.stat().st_size>65536: continue
                raw=f.read_text()
                if raw.startswith('CP003_PROPOSAL:'): return consume(t,raw[len('CP003_PROPOSAL:'):])
            time.sleep(2)
        raise TimeoutError('scheduled proposal not delivered')
    from concurrent.futures import ThreadPoolExecutor
    def api():
        claim=q.claim_lane('free-api')
        if not claim: raise ValueError('API lane blocked')
        id,row,token=claim
        try:
            t=row['task']; raw=json.dumps(payload(t))
            if not reserve(p/'ledger.db',id+'::1',daily_limit=450,token_bound=2*len(raw.encode())+16384): raise ValueError('budget')
            r=consume(t,generate(raw,key,free_confirmed=True))
            if not q.finish(id,token,r): raise ValueError('reservation lost')
            return r
        except BaseException:
            q.quarantine(id);raise
    print('Scheduled prompt:',json.dumps(payload(tasks['scheduled'])),flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a=pool.submit(run_scheduled,q,scheduled); b=pool.submit(api)
        print('API:',b.result(),flush=True);print('Scheduled:',a.result(),flush=True)
if __name__=='__main__':main()
