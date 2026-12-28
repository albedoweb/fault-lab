# Codex CLI 0.180.0: a finished command's output is not sent to the model after a kill and `resume`

    CODEX_BIN=/path/to/native/codex sh repro.sh            # kill while the second command of the script runs
    CODEX_BIN=/path/to/native/codex sh repro.sh finished   # control: kill after the script has ended

Two files, Python standard library and `sh`. `fake.py` stands in for the model on 127.0.0.1 and asks for one `exec`
script (code mode, the mode of the bundled default model) with two commands: `echo DONE-A` and a sleep. The script kills
`codex exec` with SIGKILL, prints the session-file line that already holds `DONE-A`, resumes with
`codex exec resume --last "Continue."`, and prints what the model is sent for the script.

Expected on 0.180.0: in the first form the session file has the finished command's output, and the model is sent only
`aborted` for the whole script. In the control the model is sent the output, `DONE-A` included.

Bounds: tried on macOS (arm64) only, with a scripted model; no real model was used. The kill has to come before the
`exec` script yields (30 s as this script sets it; about 10 s with default settings and two parallel commands): after that the output has already been recorded as a result. This script
kills about 5 s after the commands start. Ctrl-C (SIGINT) is a different path and is not reproduced here.

The scratch config turns off Codex's approvals and sandbox for the two commands in `fake.py`. Read both files first.

`PORT` (default 8765) and `PROXY_PORT` (a dead proxy, default 9) can be set.
