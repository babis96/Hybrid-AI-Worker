import time
from project_sync import read_pinned

class SyncCache:
    def __init__(self,reader=read_pinned,clock=time.monotonic):
        self.reader=reader
        self.clock=clock
        self.entries={}
    def read(self,repo,pin,path,credential):
        key=(repo,pin,path,str(credential))
        now=self.clock()
        due,failures,value=self.entries.get(key,(0,0,None))
        if now<due: return value
        try:
            value=self.reader(repo,pin,path,credential)
        except Exception:
            failures=min(failures+1,6)
            self.entries[key]=(self.clock()+min(900,15*2**failures),failures,None)
            return None
        self.entries[key]=(self.clock()+300,0,value)
        return value
