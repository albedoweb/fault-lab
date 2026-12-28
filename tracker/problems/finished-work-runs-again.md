## What you see

Two steps run at the same time. The first one finishes and writes its result. Then the coordinator crashes, and you start it again.

The first step runs a second time, although its result is already there. Nothing is lost, but you pay for the work twice. If the step sends a message or changes something outside, that happens twice too.

[picture: what happens]

## Why it happens

A step can be finished in two places: the worker has written its result, and the coordinator has accepted it. Between the two there is a gap.

If the crash falls into this gap, the coordinator comes back and finds a step that it had given out and never got back. It does not look for the result, so it gives the step out again.

In oh-my-hermes the coordinator is the gateway, and the lead agent accepts the results. Only this gap was a problem: when the lead had already accepted a step, it was kept after the crash and did not run again.

In Puppetmaster I saw the same gap without a crash. A worker holds its step on a lease, a right that runs out unless it is renewed. I stopped the whole job for some seconds and let it go on. The lease had run out, and the coordinator looked at it before the worker could renew it. So it gave out the step again, although its command had already run to its end.

"Run it again when you are not sure" is a common rule, known as at-least-once delivery. It is a fair choice, if the people who write the steps know about it.

## Check your own system

1. Make two steps that can run at the same time. Both write a line when they start, and the second one takes long. Delete the files of the last try first:

```
rm -f /tmp/starts.txt /tmp/A.txt /tmp/B.txt   # before each try, by hand

# the two steps
sh -c 'echo "$(date +%T) A start" >> /tmp/starts.txt; echo ok > /tmp/A.txt'
sh -c 'echo "$(date +%T) B start" >> /tmp/starts.txt; sleep 60; echo ok > /tmp/B.txt'
```

2. When `/tmp/A.txt` is there and B is still running, stop the coordinator with `kill -9`.
3. Start it again and let it finish. Then run `cat /tmp/starts.txt`.

Two lines for B are normal: it was not finished. Two lines for A mean that finished work runs again. The moment matters, so try it a few times: if A was already accepted, you test a different case.

## How to fix it

[picture: the fix]

**What I saw working**, in oh-my-hermes 5.0.8 and 6.0.1: A was kept, and only B ran again.

How it works, as its authors describe it: after a restart the system looks for the results of the steps it had given out. If a result is there, the step is not started again. The lead gets the result to check and accept.

The price: the lead has one step more to do. In my runs with 6.0.1 the reply told it to read the saved result, check it and settle the step. A lead that did so finished the run, 3 of 3. My other lead ignored the instruction, and its run stopped, 3 of 3.

**My advice, for every system:** write steps so that a second run does no harm. Give each step a fixed id, and check by this id whether the message was already sent or the change was already made.

## Where I saw it

[cases]

## Read more

- [The change in oh-my-hermes](https://github.com/rlaope/oh-my-hermes/pull/3785)
- [Idempotence Is Not a Medical Condition](https://queue.acm.org/detail.cfm?id=2187821), Pat Helland: why messages come twice, and how to live with it
