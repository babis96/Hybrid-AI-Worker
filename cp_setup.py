import json,sys,subprocess,hashlib
from pathlib import Path
from oauth_transport import private_dir,private_write
def main():
    root=Path(sys.argv[1]).resolve()
    commit=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if commit!='b637c7aa94b7572b708d618789e4c9b91b2a3175': raise ValueError('wrong acceptance checkout')
    p=private_dir()
    tasks={}
    for lane,id,module,objective in [
        ('scheduled','CP003-01','platform-adapters','Implement platformFixtureContract preserving existing exports. Follow acceptance tests. No network or writes.'),
        ('free-api','CP004-01','api-contract','Harden read-only OpenAPI planner according to acceptance tests. Preserve existing behavior for valid input.')]:
        prefix='development/onboarding/'
        tasks[lane]={'id':id,'path':prefix+module+'.mjs','test':prefix+id[:2].lower()+id[2:5]+'-acceptance.test.mjs','objective':objective}
    cfg={'commit':commit,'repository':'QA-Workstation-local','downloads':sys.argv[2],'tasks':tasks}
    private_write(p/'cp-config.json',json.dumps(cfg))
    t=tasks['scheduled']
    def read(path):return subprocess.check_output(['git','-C',str(root),'show',commit+':'+path])
    source=read(t['path'])
    prompt='Schedule a one-time action exactly two minutes from now. At execution solve this task and output only CP003_PROPOSAL: followed by a single-line JSON array with one object containing path, before_sha256, replacement (complete module). Do not output a proposal now. Task: '+json.dumps({'objective':t['objective'],'path':t['path'],'before_sha256':hashlib.sha256(source).hexdigest(),'source':source.decode(),'acceptance_tests':read(t['test']).decode()})
    private_write(p/'cp-scheduled-prompt.txt',prompt)
    print(prompt)
if __name__=='__main__':main()
