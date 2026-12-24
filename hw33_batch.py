import os,re,sys,subprocess,time
from pathlib import Path
def main():
    if len(sys.argv)!=2: raise SystemExit('explicit downloads path required')
    paths=[]
    with os.scandir(sys.argv[1]) as entries:
        for i,e in enumerate(entries):
            if i>=10000: raise ValueError('scan bound')
            if re.fullmatch(r'hw33-proposal(?: \([0-9]{1,6}\))?\.txt',e.name) and e.is_file(follow_symlinks=False):
                paths.append(Path(e.path))
                if len(paths)>10: raise ValueError('file limit')
    deadline=time.monotonic()+120
    for p in sorted(paths):
        remaining=deadline-time.monotonic()
        if remaining<=0: raise SystemExit('deadline')
        subprocess.run([sys.executable,str(Path(__file__).with_name('hw33_receive.py')),str(p)],check=True,timeout=remaining)
    print('FILES PROCESSED:',len(paths))
if __name__=='__main__': main()
