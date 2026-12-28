import datetime, subprocess, sys, time
# step.py PIDFILE sleep|python own|same
p = subprocess.Popen(['/bin/sleep', '47'] if sys.argv[2] == 'sleep' else [sys.executable, '-c', 'import time; time.sleep(47)'], start_new_session=sys.argv[3] == 'own')
open(sys.argv[1], 'w').write(f"{p.pid} {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%dT%H:%M:%S.%fZ}"); time.sleep(60)
