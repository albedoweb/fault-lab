## What you see

You set "try again two times" for a step. The step fails once, and the whole job ends as failed. The steps behind it never start.

The setting was accepted without an error, and the final message says only that the step failed. So it looks as if all three tries had failed. Only a count of the starts shows that it ran once.

[picture: what happens]

## Why it happens

Two parts of the program look at a failed step. One closes the job when a step has failed and nothing else can run. The other reads your setting and starts the step again.

In Puppetmaster the first one came first. The job was closed before the retry was looked at. The maintainer confirmed this, and also that the setting "continue after a failure" was skipped in the same way.

Such a setting is easy to miss in tests. Each part works when you test it alone. Only a full run with a step that really fails shows the problem.

## Check your own system

1. Delete the file of the last try. Then make a step that always fails and writes a line at every start:

```
rm -f /tmp/starts.txt   # before each try, by hand

# the step
sh -c 'echo start >> /tmp/starts.txt; exit 1'
```

2. Set two retries for it and run the job.
3. Count the starts:

```
wc -l /tmp/starts.txt
```

You should see 3: the first start and two retries. If you see 1, the setting does nothing. If the number keeps growing, there is no limit, and that is a problem too.

Do the same with your other settings for failures. It takes a minute for each one.

## How to fix it

[picture: the fix]

**What I saw working**, in Puppetmaster 1.57.2 and 1.57.3: the setting is applied before the job is closed. A step that always fails now starts three times, and then the job fails. A step that fails once is started again, and the job finishes.

**My advice:**

- Test every setting for failures with a full run, not only the function behind it.
- Show the count to the user, for example "attempt 1 of 3". Then a missing retry is visible.
- Before you turn retries on, make sure that a second run of the step does no harm. A step can do its work and still report a failure.

## Where I saw it

[cases]

## Read more

- [The rules for failures in Puppetmaster](https://github.com/professorpalmer/Puppetmaster/blob/v1.57.3/docs/FAILURE_POLICY.md)
- [Finished work runs again](../finished-work-runs-again/): when a step runs more often than you want
