import subprocess, sys, time
code = "import time\nfor i in range(200):\n open(%r,'a').write('x\\n'); time.sleep(0.2)" % sys.argv[1]
p = subprocess.Popen([sys.executable, '-c', code], start_new_session=sys.argv[2] == 'own')
open(sys.argv[1] + '.pid', 'w').write(str(p.pid))
time.sleep(60)
