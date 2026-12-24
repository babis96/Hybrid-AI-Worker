import json, sys
from pathlib import Path
try:
    import resource
except ImportError:
    resource = None
if resource is not None:
    resource.setrlimit(resource.RLIMIT_CPU,(2,2))
    resource.setrlimit(resource.RLIMIT_AS,(128*1024*1024,128*1024*1024))
    resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
    resource.setrlimit(resource.RLIMIT_NOFILE,(32,32))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from patch_engine import apply
try:
    task,document,patch=json.loads(sys.stdin.buffer.read(16385))
    output,result=apply(task,document,patch)
    encoded=json.dumps({'status':'PROPOSED','document':output,'result':result},allow_nan=False)
    if len(encoded.encode())>32768: raise ValueError('output limit')
    print(encoded)
except (ValueError,TypeError,KeyError):
    sys.exit(1)
