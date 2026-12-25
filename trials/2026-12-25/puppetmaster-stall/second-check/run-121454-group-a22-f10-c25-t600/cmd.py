import os, sys, time
d = '$LAB/pm/run-121454-group-a22-f10-c25-t600'
def led(e):
    open(d + '/ledger', 'a').write('%f %s %d\n' % (time.time(), e, os.getpid()))
led('start'); time.sleep(25.0); open(d + '/effects', 'a').write('effect\n'); led('end-exit0')
