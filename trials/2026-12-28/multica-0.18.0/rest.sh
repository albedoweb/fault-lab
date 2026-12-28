#!/bin/sh
# the runs after the control, under one place of the queue
for c in multica.f2 multica.f2.plain multica.f7b; do python3 drive.py run v0.18.0 $c 3 || echo FAILED $c; done
