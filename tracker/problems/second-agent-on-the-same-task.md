## What you see

An agent is working on a task. The coordinator, the process that starts the agents, crashes and starts again. A second later a new agent begins the same task. The first one is still there.

Now two agents change the same files and report on the same task. The list of runs shows only one of them as active.

[picture: what happens]

## Why it happens

After the restart the coordinator finds a run without an end. It marks this run as failed and starts the task again. For its own list this is right.

But "I lost contact with the agent" is not the same as "the agent is dead". In Multica each agent runs in its own process group, so killing the coordinator did not touch it. The new coordinator did not look for the old agent.

This happened in all my runs on the releases 0.11.1 and 0.14.1. On 0.11.1 I also tried it with the real `claude` program, answered by a scripted model: the new attempt continued the same `claude` session while the old process was still running.

On a development build I also let a real model decide what to do after the restart. In 3 of 3 runs it did not repeat the interrupted command. But it worked on the same task, and changed its status, while the first agent was still running ([record of these runs](https://github.com/albedoweb/fault-lab/blob/harness/amendments.md)).

## Check your own system

1. Start a task that writes a line and then takes long:

```
rm -f /tmp/starts.txt   # before each try, by hand

# the task
sh -c 'echo "$(date +%T) start $$" >> /tmp/starts.txt; sleep 120; echo end >> /tmp/starts.txt'
```

2. Stop the coordinator with `kill -9`, and start it again at once.
3. Wait until `/tmp/starts.txt` has a second start. Then run:

```
ps -eo pid,ppid,etime,args | grep "[s]leep 120$"
```

The second column is the number that the worker wrote next to `start`. One line with the number of the second start is good. Two lines, or one line with the first number, mean that the first worker is still there. Do it within two minutes of the first start. If the file shows `end` before the second start, the first worker ended by itself, and the test says nothing.

## How to fix it

[picture: the fix]

**What I saw working**, in Multica 0.17.0 and 0.17.1: the old agent was stopped, and only the new one finished the task.

How it works, as its authors describe it:

- The coordinator writes a record of every agent it starts: its process group and the start time.
- After a restart it first reads the records and stops the agents that are left.
- Only then does it start the tasks again. If it cannot stop an old agent, or cannot prove that a process is that agent, it writes this to its log and starts anyway.

This does not undo anything. Until the restart the old agent works on, and what it did stays. A very short gap remains too: an agent that has started but has no record yet.

**My advice:** give each attempt its own token, and refuse messages that come with an old one. Then a late "done" from the first agent cannot change the task. I saw Multica 0.14.1 refuse such a message with "This task token was rejected and is no longer usable"; 0.11.1 had accepted it. It protects the status of the task, not the files.

**And also:** give each attempt its own copy of the files, for example a git worktree. Then an old agent cannot write over the work of the new one.

## Where I saw it

[cases]

## Read more

- [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html), Martin Kleppmann: why an old owner must be refused when it comes back
- The changes in Multica: [stop the agents that are left](https://github.com/multica-ai/multica/pull/12960), [the same on a forced stop](https://github.com/multica-ai/multica/pull/12980)
