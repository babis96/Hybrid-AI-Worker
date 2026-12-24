from pathlib import Path
from linux_reuse_sandbox import run,probe
from sandbox_certification import certify
from permission_reuse import collect
from safe_reuse import stage
EXPECTED=set('cpu credentials memory network output read spawn wall write'.split())
def gate():
    result=certify()
    if type(result) is not dict or set(result)!=EXPECTED or any(v is not True for v in result.values()):
        raise ValueError('mandatory sandbox certification failed')
    inherited=run(b'',_kernel_test=True)
    if type(inherited) is not dict or set(inherited)!={'landlock','seccomp','no_new_privs','positive_read'} or any(v is not True for v in inherited.values()):
        raise ValueError('mandatory inheritance certification failed')
def collect_certified():
    gate()
    return collect(runner=probe)
def backend(root):
    def execute(id,report,approval):
        gate()
        directory=Path(root)/'reuse-approvals'/id
        return stage(report,approval,directory,collector=lambda:collect(runner=probe),runner=probe)
    return execute
