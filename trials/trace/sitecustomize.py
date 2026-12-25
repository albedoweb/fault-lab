# trace only: log lease events with wall and monotonic time; behaviour unchanged
import functools, json, os, time
P = os.environ.get('SC_TRACE')
def log(w, **k):
    with open(P, 'a') as f:
        f.write(json.dumps(dict(wall=time.time(), mono=time.monotonic(), pid=os.getpid(), what=w, **k)) + '\n')
if P:
    from puppetmaster import sqlite_store as S, store as B
    def wrap(cls, name, describe):
        orig = getattr(cls, name)
        @functools.wraps(orig)
        def w(self, *a, **k):
            log(name + ':enter')
            out = orig(self, *a, **k)
            log(name + ':exit', result=describe(out))
            return out
        setattr(cls, name, w)
    C = S.SQLiteSwarmStore
    wrap(C, 'recover_stale_tasks', lambda o: [t.role for t in o])
    wrap(C, 'heartbeat_run_and_renew_lease_opportunistic', lambda o: o[1].lease_expires_at if o[1] else None)
    wrap(C, 'claim_task', lambda o: None if o is None else str(getattr(o, 'role', o))[:20])
    wrap(B.SwarmStore, 'complete_task', lambda o: str(o)[:80])
