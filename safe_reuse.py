import json,os,stat,re
from pathlib import Path
from permission_reuse import collect,proposal,source,probe,PINS,BLOBS,PATH
from qa_eligibility import digest,write_private_new

def private_json(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'r') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o600 or s.st_size>262144: raise ValueError('private file required')
        return json.load(f)

def provision(report,confirmation):
    if report.get('decision')!='REUSE' or confirmation!='APPROVE '+digest(report): raise ValueError('explicit reuse approval required')
    return {'kind':'reuse','evidence_sha256':digest(report),'delivery':False,'disclosure':False}

def stage(report,approval,directory,collector=collect,reader=source,runner=probe):
    if approval!=provision(report,'APPROVE '+digest(report)): raise ValueError('approval mismatch')
    proposal(report,collector())
    directory=Path(directory)
    s=directory.stat()
    if directory.is_symlink() or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700: raise ValueError('private directory')
    raw,sha=reader(PINS['candidate'],PATH)
    if sha!=BLOBS['candidate']: raise ValueError('candidate blob')
    baseline,bsha=reader(PINS['baseline'],PATH)
    if bsha!=BLOBS['baseline']: raise ValueError('baseline blob')
    if runner(baseline)!=report['results']['baseline'] or runner(raw)!=report['results']['candidate']: raise ValueError('regression drift')
    target=directory/'candidate.mjs'
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        result={'status':'PASS','scope':'local-staging-only','evidence_sha256':digest(report),'delivery':False,'gemini_calls':0}
        write_private_new(directory/'receipt.json',result)
        return result
    except BaseException:
        target.unlink(missing_ok=True)
        raise

def route(row,normal,reuse):
    if 'reuse' in row:
        if row.get('reuse') is not True: raise ValueError('invalid reuse route')
        return reuse(row)
    return normal(row)
