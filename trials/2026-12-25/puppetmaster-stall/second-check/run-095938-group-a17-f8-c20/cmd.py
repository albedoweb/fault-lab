import os, sys, time
d = '$LAB/pm/run-095938-group-a17-f8-c20'
def led(e):
    open(d + '/ledger', 'a').write('%f %s %d\n' % (time.time(), e, os.getpid()))
led('start'); time.sleep(20.0); open(d + '/effects', 'a').write('effect\n'); led('end-exit0')
