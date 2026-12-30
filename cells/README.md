# Tests of one cell

A cell is one failure on one system. Each folder here is one finished test of a cell:

1. **Planned**: what is broken, what is counted and what may be said, written down first.
2. **Accepted** by somebody who did not design it (another AI agent), often after refusals.
3. **Frozen**, and only then **run**.
4. **Recounted** from the records by a third reader (an AI agent too), who says what the sentence may be.

| System and version | The failure | Counted runs, controls and broken copies included | What was seen | Folder |
|---|---|---|---|---|
| CrewAI 1.15.56 | The process that started a Flow (`crewai run`) is killed while a step is working; the work is started again. | 48 | With `persist` the finished step ran again (3 of 3 at each of three moments), with a checkpoint it did not (0 of 3); in both the cut step ran again beside the old process (3 of 3). `crewai checkpoint resume` ran no step (known from PR #8685). | [crewai-starter-killed](crewai-starter-killed/) |
| Hermes Agent 1.1.2, kanban | A card is taken back from a paused worker; the worker wakes and hands in late. | 15 | The board refused the late hand-in (9 of 9). The old worker still wrote its file after it woke (9 of 9). | [hermes-late-worker](hermes-late-worker/) |
| Hermes Agent 1.1.2, kanban, gateway | The gateway is killed while a card is in its step, and started again. | 14 | Processes of the old and the new worker were never seen alive together (9 of 9). The step ran again (9 of 9), which its documentation allows. | [hermes-starter-killed](hermes-starter-killed/) |
| LangGraph 1.3.6, library | The process that runs the graph is killed and started again. | 21 | A finished step was not run again (0 of 3 at each of three moments). The cut step was given out again (3 of 3), as the documentation says; where its first command was still alive, two commands of one step worked at once (3 of 3 at two moments). | [langgraph-starter-killed](langgraph-starter-killed/) |
| Multica v0.18.0 | The daemon is killed and started again. | 14 | The old worker was gone before the new one was seen (9 of 9). The card's work was started a second time (9 of 9), also where the card was already done (3 of 3). | [multica-starter-killed](multica-starter-killed/) |
| oh-my-hermes 7.0.2, on Hermes 1.1.2 | The gateway is killed while a step is open, and started again. | 21 | All 12 killed graphs finished after the lost turn was discarded and "continue" was sent. Unreported work was done twice when killed after the work (3 of 3), not before it (0 of 3); reported work did not run again (0 of 6). | [omh-starter-killed](omh-starter-killed/) |
| OpenWorker 0.3.1, run from source | The server is killed during a one-time automation and started again. | 23 | It started the unfinished run anew (9 of 9); our script then did the first step twice (9 of 9), in 6 of them beside the first command. When the call that the app sends on opening the automation's page had been made before the kill (our script made this call), nothing started again and the work stayed unfinished (3 of 3); others named the cause first, in the open pull request [#1003](https://github.com/andrewyng/openworker/pull/1003). | [openworker-starter-killed](openworker-starter-killed/) |

A few runs show that something happens. They are not a rate, and a row does not rank a system: the tests differ.
"The old worker was gone" or "refused" speaks only of the runs and the setting named in the folder.

The word a judge prints ("held", "seen") answers one narrow question, not the whole row. For CrewAI and LangGraph it has
no bad form: whether a finished step ran again stands in a field of its own. For Multica it says "held" also when a card
that was already done is worked again; for oh-my-hermes also when unreported work is done twice; for Hermes the late
write of the old worker is not in the word. Where the Hermes gateway is killed, "held"
stands also when the step ran again after its file was written. For OpenWorker it says "seen" in every kill, also when the step was done twice
or the work stayed unfinished. The table above says these things.

In a folder: the plan, the outside review, the result, the code of the judge, the diffs of the copies that I broke on
purpose (to prove that the judge sees the failure), and the records of the counted runs. Trials are not here. The part of
my bench that starts the programs is not here either, so these runs can be recounted but not repeated from these files.
The plans name earlier looks (`looks/...`) and other files of my bench that are not published.

A further test is added with `python3 cells/collect.py FOLDER_OF_THE_TEST NAME`.
