import os,re,stat,subprocess,sys,time
from pathlib import Path
from local_proposal import read_proposal
NAME=re.compile(r'hw31-proposal(?: \([0-9]{1,6}\))?\.txt\Z')
def scan(folder,limit=3):
    if type(limit) is not int or not 1<=limit<=10: raise ValueError('limit')
    found=[]
    with os.scandir(folder) as entries:
        for i,e in enumerate(entries):
            if i>=10000: raise ValueError('directory scan bound')
            if NAME.fullmatch(e.name) and e.is_file(follow_symlinks=False):
                found.append(Path(e.path))
                if len(found)>limit: raise ValueError('too many proposals')
    return sorted(found)
def run(folder,consume,limit=3,seconds=120):
    if type(seconds) is not int or not 1<=seconds<=300: raise ValueError('time bound')
    deadline=time.monotonic()+seconds
    results=[]
    for path in scan(folder,limit):
        remaining=deadline-time.monotonic()
        if remaining<=0: break
        proposal=read_proposal(path)
        code=consume(path,remaining)
        results.append((path.name,code))
        if code!=0: break
    return results
def main():
    if len(sys.argv)!=2: raise SystemExit('explicit inbox directory required')
    def consume(path,remaining):
        return subprocess.run([sys.executable,str(Path(__file__).with_name('local_proposal.py')),str(path)],timeout=remaining).returncode
    print(run(sys.argv[1],consume))
if __name__=='__main__': main()
