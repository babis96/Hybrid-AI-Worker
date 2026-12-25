import os,sqlite3,tempfile
from pathlib import Path
from contextlib import closing

def schema(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        if c.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise ValueError('integrity')
        return (c.execute('PRAGMA user_version').fetchone(),c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall())

def additive_schema(before,after,allowed):
    if before[0]!=after[0]: return False
    old=set(before[1]); new=set(after[1])
    return old<=new and new-old<=allowed

def startup_additions():
    with closing(sqlite3.connect(':memory:')) as c:
        c.execute("CREATE TABLE live_attempts(identity TEXT PRIMARY KEY, state TEXT NOT NULL, evidence TEXT)")
        c.execute("CREATE TABLE task_owners (id TEXT, nonce TEXT, boot TEXT, ns INTEGER, pid INTEGER, started TEXT, PRIMARY KEY(id,nonce))")
        c.execute("CREATE TABLE task_installations (id TEXT, nonce TEXT, host TEXT NOT NULL, PRIMARY KEY(id,nonce))")
        return set(c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master"))

def isolated_check(root,probe,*,allow_startup_additions=False):
    with tempfile.TemporaryDirectory() as d:
        copy=Path(d)
        for name in ('ledger.db','service-backlog.db'):
            if not allow_startup_additions: continue
            with closing(sqlite3.connect((root/name).resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(copy/name)) as dst:
                src.backup(dst)
        before={p.name:schema(p) for p in copy.glob('*.db')}
        probe(copy)
        after={p.name:schema(p) for p in copy.glob('*.db')}
        if before.keys()!=after.keys(): raise ValueError('incompatible databases')
        for name in before:
            allowed=startup_additions() if allow_startup_additions and name=='ledger.db' else set()
            if not additive_schema(before[name],after[name],allowed):
                raise ValueError('incompatible schema: '+name)
            with closing(sqlite3.connect((root/name).resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(copy/name)) as dst:
                for kind,table,_,_ in before[name][1]:
                    if kind!='table': continue
                    ident='"'+table.replace('"','""')+'"'
                    from collections import Counter
                    if Counter(src.execute('SELECT * FROM '+ident))!=Counter(dst.execute('SELECT * FROM '+ident)):
                        raise ValueError('migration changed existing data: '+table)
                for kind,table,_,_ in set(after[name][1])-set(before[name][1]):
                    if kind=='table' and dst.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone()[0]:
                        raise ValueError('new table not empty')


def switch(pointer,target):
    if not target.is_dir(): raise ValueError('release directory')
    with tempfile.TemporaryDirectory(dir=pointer.parent) as d:
        link=Path(d)/'next'
        link.symlink_to(target.resolve(),target_is_directory=True)
        os.replace(link,pointer)
        fd=os.open(pointer.parent,os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)

def activate(pointer,candidate,stop,start,healthy):
    if not pointer.is_symlink(): raise ValueError('existing release pointer required')
    old=pointer.resolve(strict=True)
    stop()
    try:
        switch(pointer,candidate)
        start()
        if healthy() is not True: raise ValueError('candidate unhealthy')
    except BaseException:
        stop()
        switch(pointer,old)
        start()
        if healthy() is not True: raise RuntimeError('rollback unhealthy')
        raise


import fcntl
import stat

def upgrade(pointer, candidate, root, probe, stop, start, healthy):
    pointer = Path(pointer)
    candidate = Path(candidate).resolve(strict=True)
    root = Path(root)
    if not pointer.is_symlink():
        raise ValueError("existing release required")
    old = pointer.resolve(strict=True)
    if candidate == old or not candidate.is_dir():
        raise ValueError("invalid candidate")
    lock_path = pointer.parent / "upgrade.lock"
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "a") as lock:
        info = os.fstat(lock.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600:
            raise ValueError("unsafe upgrade lock")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if pointer.resolve(strict=True) != old:
            raise ValueError("release changed")
        isolated_check(root, probe)
        activate(pointer, candidate, stop, start, healthy)
        return {"status": "PASS", "release": str(candidate), "previous": str(old)}
