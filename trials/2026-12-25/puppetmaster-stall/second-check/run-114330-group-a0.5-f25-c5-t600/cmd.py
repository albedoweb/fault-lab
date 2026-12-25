import os, sys, time
d = '$LAB/pm/run-114330-group-a0.5-f25-c5-t600'
def led(e):
    open(d + '/ledger', 'a').write('%f %s %d\n' % (time.time(), e, os.getpid()))
led('start'); time.sleep(5.0); open(d + '/effects', 'a').write('effect\n'); led('end-exit0')
