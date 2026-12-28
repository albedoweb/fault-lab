# Puppetmaster 1.57.9 on Linux: the check of #332

Trial runs, not counted. Debian 12 container, Python 3.12.16, no model. A worker was killed with `kill -9` while its shell command worked; the command was gone after 0.07 to 0.09 s, 3 of 3.
The script is [`kill.sh`](../../2026-12-28/puppetmaster-1.58.0/kill.sh). `kill.txt` is its output. Each `verdict.json` was made from one line of it.

**Added December 28, 2026.** The records here do not hold the pid of the killed worker. The script checked that the pid was a worker, not the run,
and printed the start of its command line, not the number. It also did not look afterwards whether the worker was gone; what is recorded is that
the worker's command was gone. The script for later versions writes both. No record and no result changed.
