import ctypes as C,os,sys,platform,errno
class Rule(C.Structure):
    _pack_=1
    _fields_=[('access',C.c_uint64),('parent',C.c_int32)]
def enforce():
    if platform.machine() not in ('x86_64','aarch64'): raise RuntimeError('architecture')
    libc=C.CDLL(None,use_errno=True)
    lib=C.CDLL('libseccomp.so.2')
    def call(n,*args):
        r=libc.syscall(n,*args)
        if r<0: raise OSError(C.get_errno(),os.strerror(C.get_errno()))
        return r
    if call(444,0,0,1)<7: raise RuntimeError('Landlock ABI')
    if libc.prctl(38,1,0,0,0): raise RuntimeError('no_new_privs')
    mask=(1<<16)-1
    attr=C.c_uint64(mask)
    fd=call(444,C.byref(attr),C.sizeof(attr),0)
    try:
        for path,access in [('/usr',13),('/lib',13),('/lib64',13),('/bin',13),('/work',12),('/proc',12),('/dev/null',6),('/dev/urandom',4),('/dev/random',4)]:
            if not os.path.exists(path): continue
            p=os.open(path,os.O_PATH|os.O_CLOEXEC)
            try: call(445,fd,1,C.byref(Rule(access,p)),0)
            finally: os.close(p)
        call(446,fd,0)
    finally: os.close(fd)
    lib.seccomp_init.argtypes=[C.c_uint32]; lib.seccomp_init.restype=C.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[C.c_char_p]; lib.seccomp_syscall_resolve_name.restype=C.c_int
    lib.seccomp_rule_add.argtypes=[C.c_void_p,C.c_uint32,C.c_int,C.c_uint]
    lib.seccomp_load.argtypes=[C.c_void_p]
    lib.seccomp_release.argtypes=[C.c_void_p]
    ctx=lib.seccomp_init(0x7fff0000)
    if not ctx: raise RuntimeError('seccomp init')
    try:
        for name in ('socket','socketpair','connect','bind','listen','accept','accept4','ptrace','mount','umount2','unshare','setns','bpf','perf_event_open','keyctl','add_key','request_key','io_uring_setup','io_uring_enter','io_uring_register'):
            nr=lib.seccomp_syscall_resolve_name(name.encode())
            if nr<0 or lib.seccomp_rule_add(ctx,0x50000|errno.EPERM,nr,0): raise RuntimeError('seccomp rule '+name)
        if lib.seccomp_load(ctx): raise RuntimeError('seccomp load')
    finally: lib.seccomp_release(ctx)
if __name__=='__main__':
    enforce()
    os.execv(sys.argv[1],sys.argv[1:])
