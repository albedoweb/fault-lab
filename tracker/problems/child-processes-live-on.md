## What you see

An agent hits its time limit. The system stops it and starts the task again. But a process that the first agent had started, for example a development server, is still running next to the new attempt.

It can hold a port, use memory, or change files that the new agent is working on. The board shows nothing: there the first attempt is over.

[picture: what happens]

## Why it happens

A system usually stops a worker in one of two ways: it signals one process, or it signals the worker's process group. A child normally stays in the group of its parent.

But a child can leave. A background server or a tool that turns itself into a daemon often starts its own group or its own session. A signal to the old group does not reach it.

In my tests of Hermes Agent and Multica a plain child of the stopped command was always stopped. Children that had left its group lived on (on Multica, in versions before 0.17.2). On Hermes Agent 1.1.2 a command that the agent had started in the background lived on too, in 3 of 3 runs; its source code does this on purpose.

On Hermes Agent the dispatcher signals one process, not a group. The agent then ends itself, and the command it was waiting for, which
has a group of its own, is ended too. On 1.1.2 my records show what ends that command: `process_supervisor.sh`, a small script that Hermes starts beside each agent. In such a system a test with a plain child passes and shows you nothing.

## Check your own system

1. Save this as `leave.sh`. It starts one plain child and one child in its own session, and then hangs:

```
sleep 601 &
python3 -c 'import os; os.setsid(); os.execvp("sleep", ["sleep", "602"])' &
exec sleep 603
```

2. Let a worker run `sh leave.sh` with a limit of 20 seconds. Turn retries off, because a retry starts the same processes again. While it runs, the command of step 3 must show three lines.
3. When the system says that the worker timed out, run:

```
ps -eo pid,ppid,pgid,etime,args | grep "[s]leep 60[123]"
```

No lines is the good answer. If you see `sleep 602`, children that leave the group live on. If you see `sleep 601`, even plain children do. If you see `sleep 603`, the command itself was not stopped. Stop them by process id.

## How to fix it

[picture: the fix]

**What I saw working**, in Multica 0.17.2 on macOS: in 6 of 6 runs all children were gone before the next attempt began.

How it works, as its authors describe it:

- Every run gets its own mark in the environment, and its children inherit it.
- At the time limit the system looks for all processes of the run: by the group, by the mark and, on macOS, by who started whom.
- It stops them first and starts the next attempt after that.

The authors name two limits too. A child that leaves the group and also clears its environment can still escape. On macOS, so can a program of the system itself, if its parent ends before Multica has listed it.

**My advice, not tested by me:** on Linux, run every attempt in its own cgroup, for example as a systemd unit. A child cannot leave it by starting a new session, and you can stop the whole group at once.

## Where I saw it

[cases]

## Read more

- [Linux manual, setsid(2)](https://man7.org/linux/man-pages/man2/setsid.2.html): how a process leaves its group and session
- [Linux manual, cgroups(7)](https://man7.org/linux/man-pages/man7/cgroups.7.html): how to keep a group of processes together
- [The change in Multica](https://github.com/multica-ai/multica/pull/13109), with its limits
