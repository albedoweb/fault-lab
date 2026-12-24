## What you see

An agent is working on a task. The coordinator, the process that starts the agents, crashes and starts again. A second later a new agent begins the same task. The first one is still there.

Now two agents change the same files and report on the same task. The list of runs shows only one of them as active.

[picture: what happens]

## Why it happens

After the restart the coordinator finds a run without an end. It marks this run as failed and starts the task again. For its own list this is right.

But "I lost contact with the agent" is not the same as "the agent is dead". In Multica each agent runs in its own process group, so killing the coordinator did not touch it. The new coordinator did not look for the old agent.

This happened in all my runs on the versions before the fix, and also with the real `claude` program, answered by a scripted model. There the new attempt continued the same `claude` session while the old process was still running.

## Check your own system

1. Start a task that writes a line and then takes long:

```
sh -c 'echo "$(date +%T) start $$" >> /tmp/starts.txt; sleep 120; echo end >> /tmp/starts.txt'
```

2. Stop the coordinator with `kill -9`, and start it again at once.
3. When the task shows a new attempt, run:

```
ps -eo pid,ppid,etime,command | grep "[s]leep 120$"
```

One line is good. Two lines with different times mean two workers on one task. Do it within two minutes, before the first one ends by itself.

## How to fix it

[picture: the fix]

**What I saw working**, in Multica since 0.17.0:

- The coordinator writes a record of every agent it starts: the process and its start time.
- After a restart it first reads the records and stops the agents that are left.
- Only then does it start the tasks again.

This makes the time with two agents shorter, but it does not undo anything. What the old agent did before the restart stays, and until the restart it works on.

**One more thing helps:** give each attempt its own token, and refuse messages that come with an old one. Then a late "done" from the first agent cannot change the task. I saw Multica refuse such a message with "This task token was rejected and is no longer usable". It protects the status of the task, not the files.

**My advice:** give each attempt its own copy of the files, for example a git worktree. Then an old agent cannot write over the work of the new one.

## Where I saw it

[cases]

## Read more

- [How to do distributed locking](https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html), Martin Kleppmann: why an old owner must be refused when it comes back
- The changes in Multica: [stop the agents that are left](https://github.com/multica-ai/multica/pull/12960), [the same on a forced stop](https://github.com/multica-ai/multica/pull/12980)
