"""Per-process facts on macOS through libproc. Only pids we already know are asked about: nothing lists all processes."""
import ctypes
import os
import signal

_lib = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True)


class _BsdInfo(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in (
        'flags', 'status', 'xstatus', 'pid', 'ppid', 'uid', 'gid', 'ruid', 'rgid', 'svuid', 'svgid', 'rfu')] + [
        ('comm', ctypes.c_char * 16), ('name', ctypes.c_char * 32)] + [
        (n, ctypes.c_uint32) for n in ('nfiles', 'pgid', 'pjobc', 'tdev', 'tpgid')] + [
        ('nice', ctypes.c_int32), ('start_sec', ctypes.c_uint64), ('start_usec', ctypes.c_uint64)]


def info(pid):
    """Facts about one live process, or None (gone or zombie)."""
    b = _BsdInfo()
    n = _lib.proc_pidinfo(int(pid), 3, ctypes.c_uint64(0), ctypes.byref(b), ctypes.sizeof(b))
    if n != ctypes.sizeof(b) or b.status == 5:
        return None
    try:
        sid = os.getsid(pid)
    except OSError:
        sid = None
    return {'pid': int(pid), 'ppid': b.ppid, 'pgid': b.pgid, 'sid': sid,
            'start': '%d.%06d' % (b.start_sec, b.start_usec), 'name': (b.name or b.comm).decode('utf-8', 'replace')}


def _list(fn, arg):
    buf = (ctypes.c_int * 1024)()
    n = fn(int(arg), buf, ctypes.sizeof(buf))
    return [p for p in buf[:max(n, 0)] if p > 0]


def children(pid):
    return _list(_lib.proc_listchildpids, pid)


def group(pgid):
    return _list(_lib.proc_listpgrppids, pgid)


def same(pid, start):
    i = info(pid)
    return bool(i) and i['start'] == start


def safe_kill(pid, start, sig=signal.SIGKILL):
    """Signal a process only if pid AND start time still name the one we recorded."""
    if pid <= 1 or pid == os.getpid() or not same(pid, start):
        return False
    try:
        os.kill(pid, sig)
        return True
    except ProcessLookupError:
        return False
