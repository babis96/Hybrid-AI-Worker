"""Run only in a disposable subprocess; never restrict the orchestrator."""
import ctypes as C,os,errno,platform,sys,tempfile,json
def landlock():
    if platform.machine() not in ('x86_64','aarch64'): raise RuntimeError('unsupported architecture')
    libc=C.CDLL(None,use_errno=True)
    def checked(n,*args):
        r=libc.syscall(n,*args)
        if r<0: raise OSError(C.get_errno(),os.strerror(C.get_errno()))
        return r
    abi=checked(444,0,0,1)
    if abi<7: raise RuntimeError('ABI 7 required')
    with tempfile.TemporaryDirectory() as d:
        path=d+'/fixture'
        with open(path,'w') as f: f.write('control')
        with open(path) as f: assert f.read()=='control'
        attr=C.c_uint64(1<<2)
        fd=checked(444,C.byref(attr),C.sizeof(attr),0)
        if libc.prctl(38,1,0,0,0)!=0: raise RuntimeError('no_new_privs')
        checked(446,fd,0)
        os.close(fd)
        try:
            with open(path): pass
        except PermissionError as e:
            if e.errno!=errno.EACCES: raise
        else: raise RuntimeError('Landlock did not deny')
    return {'abi':abi,'read_denied':True}

def seccomp():
    libc=C.CDLL(None,use_errno=True)
    lib=C.CDLL('libseccomp.so.2')
    lib.seccomp_init.argtypes=[C.c_uint32]; lib.seccomp_init.restype=C.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[C.c_char_p]; lib.seccomp_syscall_resolve_name.restype=C.c_int
    lib.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint]
    lib.seccomp_load.argtypes=[C.c_void_p]
    lib.seccomp_release.argtypes=[C.c_void_p]
    nr=lib.seccomp_syscall_resolve_name(b'getppid')
    if nr<0 or libc.syscall(nr)<=0: raise RuntimeError('positive control')
    ctx=lib.seccomp_init(0x7fff0000)
    if not ctx: raise RuntimeError('seccomp init')
    try:
        if lib.seccomp_rule_add(ctx,0x00050000|errno.EPERM,nr,0)!=0: raise RuntimeError('rule')
        if lib.seccomp_load(ctx)!=0: raise RuntimeError('load')
        C.set_errno(0)
        if libc.syscall(nr)!=-1 or C.get_errno()!=errno.EPERM: raise RuntimeError('seccomp did not deny')
    finally: lib.seccomp_release(ctx)
    return {'syscall_denied':True}
if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ('landlock','seccomp'): raise SystemExit(2)
    print(json.dumps({'landlock':landlock,'seccomp':seccomp}[sys.argv[1]]()))
