import os,sqlite3,tempfile
from pathlib import Path
from contextlib import closing

def schema(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        if c.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise ValueError('integrity')
        return (c.execute('PRAGMA user_version').fetchone(),c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall())

def isolated_check(root,probe):
    with tempfile.TemporaryDirectory() as d:
        copy=Path(d)
        for name in ('ledger.db','service-backlog.db'):
            with closing(sqlite3.connect((root/name).resolve().as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(copy/name)) as dst:
                src.backup(dst)
        before={p.name:schema(p) for p in copy.glob('*.db')}
        probe(copy)
        if before!={p.name:schema(p) for p in copy.glob('*.db')}: raise ValueError('incompatible schema')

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
