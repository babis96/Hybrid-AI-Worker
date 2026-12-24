"""Offline listing only, with explicit trusted dependency directory and OS isolation."""
import os,subprocess,shutil,tempfile
from pathlib import Path
def list_tests(work,dependencies):
    work=Path(work).resolve(); dependencies=Path(dependencies).resolve()
    cli=dependencies/'@playwright'/'test'/'cli.js'
    if not cli.is_file() or not cli.resolve().is_relative_to(dependencies): raise ValueError('missing trusted Playwright')
    bwrap=shutil.which('bwrap'); node=shutil.which('node')
    if not bwrap or not node or not Path(node).resolve().is_relative_to('/usr'): raise ValueError('offline sandbox unavailable')
    if (work/'node_modules').exists(): raise ValueError('unexpected dependencies')
    (work/'node_modules').mkdir()
    with tempfile.TemporaryFile() as output:
        cmd=[bwrap,'--unshare-all','--die-with-parent','--new-session','--clearenv','--ro-bind','/usr','/usr','--ro-bind-try','/lib','/lib','--ro-bind-try','/lib64','/lib64','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',str(work),'/work','--ro-bind',str(dependencies),'/work/node_modules','--chdir','/work','--setenv','QA_PILOT_RUN_DIR','/tmp/qa-run','--setenv','HOME','/tmp','--setenv','PATH','/usr/bin:/bin',node,'/work/node_modules/@playwright/test/cli.js','test','--list','--reporter=list','--output=/tmp/qa-run/test-results','--project=Firefox','--project=WebKit','checkout.spec.ts','pricing.spec.ts']
        import resource
        def limits():
            resource.setrlimit(resource.RLIMIT_FSIZE,(262144,262144))
            resource.setrlimit(resource.RLIMIT_CPU,(20,20))
        r=subprocess.run(cmd,stdout=output,stderr=subprocess.STDOUT,timeout=45,env={'PATH':os.defpath},preexec_fn=limits)
        if r.returncode:
            output.seek(0)
            raise RuntimeError('isolated Playwright listing failed; exit='+str(r.returncode)+'; diagnostic='+output.read(4096).decode('utf-8','replace'))
        output.seek(0); data=output.read(262145)
        if len(data)>262144: raise ValueError('output limit')
        if b'Total: 0 tests' in data: raise RuntimeError('empty discovery')
        import re
        totals=re.findall(rb'Total: (\d+) tests? in (\d+) files?',data)
        if len(totals)!=1 or int(totals[0][0])<1: raise RuntimeError('invalid discovery total')
        return {'listing_scope':'selected-browser-tests','listed_tests':int(totals[0][0]),'listed_files':int(totals[0][1]),'listing_executed':True,'project_tests_executed':False,'output_sha256':__import__('hashlib').sha256(data).hexdigest()}
