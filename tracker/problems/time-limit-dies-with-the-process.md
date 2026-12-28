## What you see

A command of an agent has a time limit of 20 seconds. Fifteen minutes later it is still running.

Between the two, the process that started the command died: it crashed, the machine ran out of memory, or somebody ran `kill -9`. The task may stay "in progress" for good, and the tasks behind it never start. The status can also be wrong: in Paperclip a command finished long after its limit and marked its task as done, and about 20 seconds later the server marked the same run as failed.

[picture: what happens]

## Why it happens

In the source code of both systems the limit is a timer in the memory of one process: the server in Paperclip, the worker in Puppetmaster. When this process is killed, the timer is gone.

By default, macOS and Linux do not stop a command when its parent dies. So the command goes on, and nobody counts the time.

A normal stop hides the problem. When I stopped the Paperclip server politely, it stopped the command too. Only a hard kill shows what a real crash does.

## Check your own system

1. Start a task that runs `sleep 600`, with a limit of 30 seconds and without retries.
2. Make sure that `sleep 600` is running. Find the process that counts the time, usually the server or the worker, and stop it with `kill -9`.
3. If it was a server, start it again.
4. Wait for the limit and one minute more. Then run:

```
ps -eo pid,ppid,etime,args | grep "[s]leep 600"
```

The third column is the running time. If a `sleep 600` is there for longer than 30 seconds, your limit did not survive. Stop it by its process id.

Two things can fool you. You may have killed a wrapper such as `npm`, and the real server is alive. Or you killed the main process of a container, and everything in it died.

## How to fix it

[picture: the fix]

**What I saw working**, in Puppetmaster 1.57.3: I killed the worker, and its command was gone within about half a second, in 4 of 4 runs.

How it works, as its author describes it:

- The worker writes a record of every command to disk: its process id and its start time.
- A supervisor checks all workers twice a second.
- When a worker is dead, the supervisor reads the record and stops the command.

The start time is there because the operating system uses old process ids again. The supervisor also has to collect dead workers all the time: a dead process that nobody has collected looks alive. Version 1.57.2 missed that while another step was waiting for the same folder: in my test a command with a 30-second limit ran for 270 seconds.

One small gap stays, and the documentation names it: a worker killed after it starts a command and before it writes the record leaves that command running.

**My advice, not seen in these systems:** store the deadline with the task. After a restart, check it before you start anything new. This covers the case when the server itself dies.

## Where I saw it

[cases]

## Read more

- [Python, subprocess.run](https://docs.python.org/3/library/subprocess.html#subprocess.run): a `timeout` that your own process counts
- [systemd, RuntimeMaxSec=](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html): a limit that the service manager holds, not your program
- [Crash-Only Software](https://www.usenix.org/conference/hotos-ix/crash-only-software), George Candea and Armando Fox
