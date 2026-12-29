"""state.py STATE_DIR: the saved job and task words, the last failure text, and task.recovered count."""
import json, sqlite3, sys
c = sqlite3.connect('file:%s/state.sqlite3?mode=ro' % sys.argv[1], uri=True)
get = lambda t: [json.loads(r[0]) for r in c.execute('SELECT data FROM ' + t)]
ev = [r[0] for r in c.execute('SELECT event FROM events ORDER BY id')]
print('job', [j.get('status') for j in get('jobs')], '| tasks', [(t.get('role'), t.get('status')) for t in get('tasks')],
      '| claimed', ev.count('task.claimed'), 'recovered', ev.count('task.recovered'))
