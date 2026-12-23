"""Bounded subprocess for trusted synthetic operations only (Linux)."""
import json, os, subprocess, sys, tempfile
from pathlib import Path
from contracts import validate_task

def _execute(task, document, patch, timeout=3):
    validate_task(task)
    if type(timeout) not in (int,float) or not 0<timeout<=5:
        raise ValueError('invalid timeout')
    payload=json.dumps([task,document,patch],allow_nan=False).encode()
    if len(payload)>16384: raise ValueError('input limit')
    worker=Path(__file__).with_name('synthetic_child.py').resolve()
    with tempfile.TemporaryDirectory() as cwd:
        try:
            p=subprocess.run([sys.executable,'-I',str(worker)],input=payload,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=cwd,
                env={'PATH':os.defpath,'LANG':'C.UTF-8'},timeout=timeout,check=False)
        except subprocess.TimeoutExpired:
            return {'status':'TIMEOUT'}
        if p.returncode or len(p.stdout)>32768:
            return {'status':'REJECTED'}
        return json.loads(p.stdout)

def execute(task, document, patch, timeout=3, *, ledger, limit=10):
    from ledger import Ledger
    if type(ledger) is not Ledger: raise ValueError('persistent ledger required')
    token=ledger.reserve_budget(task,limit)
    if token is None: return {'status':'BLOCKED'}
    try:
        outcome=_execute(task,document,patch,timeout)
        state='COMPLETE' if outcome['status']=='PROPOSED' else 'FAILED'
        if not ledger.transition(task,token,state,outcome):
            raise RuntimeError('checkpoint rejected')
        return outcome
    except Exception:
        ledger.transition(task,token,'FAILED',{'status':'FAILED'})
        raise
