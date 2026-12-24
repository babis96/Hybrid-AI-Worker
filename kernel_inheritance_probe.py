import os,socket,errno,json
def denied(fn,expected):
    try: fn()
    except OSError as e:
        if e.errno==expected: return True
        raise
    raise RuntimeError('unexpected permission')
with open('/work/candidate.mjs','rb') as f: assert f.read()==b''
with open('/proc/self/status') as f:
    status=dict(line.strip().split(':',1) for line in f if ':' in line)
assert status['NoNewPrivs'].strip()=='1'
assert status['Seccomp'].strip()=='2'
assert denied(lambda:os.open('/tmp',os.O_RDONLY|os.O_DIRECTORY),errno.EACCES)
assert denied(lambda:socket.socket(socket.AF_INET,socket.SOCK_STREAM),errno.EPERM)
print(json.dumps({'landlock':True,'seccomp':True,'no_new_privs':True,'positive_read':True}))
