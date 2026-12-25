## What you see

A lead agent has started a few child agents. One of them needs a yes from a person. The person thinks for a minute, and in that minute the number of model calls goes up, although nothing is being done.

If the person takes longer, the team can use up its model calls before the answer comes.

[picture: what happens]

## Why it happens

The lead has a call that waits for a child. In OpenWorker I gave it a time of 20 seconds. While the child was waiting for a person, the call did not use this time. It came back almost at once with the status "waiting".

The lead sees that nothing has changed, so it waits again. For an agent every such round is one more model call.

In my test a scripted "person" answered after 60 seconds, and each model answer took 2 seconds. My lead made 28 calls in that minute, and the whole team used 45 of its 100 model calls. At that speed the budget lasts for about three minutes of thinking.

**The lead in this test is my script**, and it simply calls again. I did not test what a real model does here. The approval itself worked every time: the child started its work only after the answer.

## Check your own system

1. Start a lead with one child that must ask a person before it acts.
2. When the question appears, do not answer. Write down the number of model calls.
3. Wait one minute and look at the number again.

It should grow by a few calls at most. If it grows all the time, look in the log at how long each wait call took. A wait of 20 seconds that takes less than a second is this problem.

For OpenWorker the test is in [fault-lab](https://github.com/albedoweb/fault-lab/blob/harness/REPRODUCE.md):

```
python3 run_cell.py --system openworker --fault F10 --reviewer stamp \
  --ow-approvals always --ow-model-delay 2 --ow-human-delay 60
```

It prints `PASS`, because the approval worked. The number of calls is in `verdict.json`, under `ow_timing`, `wait_summary`.

## How to fix it

I have not seen a fix working yet. **This is my advice:**

- **In the system:** a wait should return when something changes or when its time is over. "Still waiting for a person" is not a change.
- **If it has to return at once,** say so in the documentation, and say what the lead should do instead of calling again.
- **In your own lead:** if the answer is the same as before, pause in code, without a model call, and make the pause longer each time.
- **For long decisions:** end the turn, and start the lead again when the answer is there.

## Where I saw it

[cases]

## Read more

- [Exponential Backoff And Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/), Marc Brooker: how to call again without calling all the time
