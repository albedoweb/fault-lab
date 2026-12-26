#!/bin/sh
# usage (under one_run.py): repro_one.sh VERSION PAUSE_SECONDS LABEL ; one line into results/repro.tsv
L=$LAB; V=$1; S=$2
R=$L/runs/repro/v$V-s$S-$3; mkdir -p "$R" "$L/results" || exit 2
env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin TMPDIR=$L/tmp DO_NOT_TRACK=1 PYTHONDONTWRITEBYTECODE=1 RUNROOT="$R" \
  PM=$L/v$V/bin/puppetmaster /bin/bash $L/scripts/repro.sh $S > "$R/out.txt" 2>&1 < /dev/null
n=$(sed -n '/--- at the end:/,$p' "$R/out.txt" | grep -c '^start')
e=$(sed -n '/--- at the end:/,$p' "$R/out.txt" | grep -c '^end')
x=$(sed -n 's/^exit of run: //p' "$R/out.txt")
printf '%s\t%s\t%s\tstarts=%s\tends=%s\texit=%s\n' "$V" "$S" "$3" "$n" "$e" "$x" | tee -a $L/results/repro.tsv
[ "$n" -ge 1 ] && [ -n "$x" ]
