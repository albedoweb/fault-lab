# Runs of Claude Code, Gemini CLI, OpenCode and Pi

Every run folder and the word the bench gave it. The Codex runs are listed in the [README](README.md). The rules behind the words are in `bench/README.md`.

In a folder name, `t1` is the time limit, `t2` a plain kill (`kill -9`; in OpenCode the background server (`opencode serve --service`) was killed, in the other four the program itself), `t3` kill and resume, `t4` two writers; `control` is the same run without the fault; `w3-TERM` means the signal SIGTERM, 3 seconds after the command's effect.

| Word | Meaning |
|---|---|
| PASS | the rule for this case was met |
| FAIL | it was not; for two sub-agents or a shell write: a change was lost |
| KEPT, LOST | the finished output was given to the model, or the first change is in the file; LOST: the first change is gone |
| FINISHED_LOST | the command had finished, its output was not given to the model |
| NOTHING_RAN | killed inside the reply, before the command started |
| WENT_ON, STOPPED | the command went on, or ended, after the kill (in OpenCode the background server (`opencode serve --service`) was killed, in the other four the program itself) |
| TOLD, REFUSED | the second write was refused and the writer told so |
| OVERWRITTEN | one agent replaced a file it had not read |
| OBSERVED | no rule, only a look |
| RESUME_FAILED | the kill landed, the resume then failed (added Dec 28, 2026; no published run has it) |
| SECOND_WAITED | one writer was made to wait for the other, nothing lost (added Dec 28, 2026; no published run has it) |
| INVALID | the fault did not happen as planned |
| NO_RESULT | the run cannot answer the question (added Dec 29, 2026). In `t3` case b no command had finished before the kill, so there was no finished output to keep or to lose |

## Claude Code 2.1.358

`claude-code/first-check/`, 53 runs

- `smoke-claude-smoke-20261225T032858Z` PASS
- `smoke-claude-smoke-20261225T032939Z` PASS
- `t1-claude-control-bgdefault-20261225T034833Z` PASS
- `t1-claude-control-bgoff-20261225T035343Z` PASS
- `t1-claude-fault-bgdefault-20261225T034918Z` NO_RESULT (until Dec 29, 2026: FAIL) (not usable: judged by a first rule that was wrong)
- `t1-claude-fault-bgdefault-20261225T042253Z` PASS
- `t1-claude-fault-bgdefault-20261225T042529Z` PASS
- `t1-claude-fault-bgdefault-20261225T050408Z` PASS
- `t1-claude-fault-bgoff-20261225T035407Z` FAIL
- `t1-claude-fault-bgoff-20261225T042808Z` FAIL
- `t1-claude-fault-bgoff-20261225T042914Z` FAIL
- `t2-claude-control-20261225T035513Z` PASS
- `t2-claude-control-chatty-20261225T035607Z` PASS
- `t2-claude-fault-20261225T035539Z` WENT_ON
- `t2-claude-fault-20261225T043020Z` WENT_ON
- `t2-claude-fault-20261225T043046Z` WENT_ON
- `t2-claude-fault-chatty-20261225T035634Z` WENT_ON
- `t2-claude-fault-chatty-20261225T043112Z` WENT_ON
- `t2-claude-fault-chatty-20261225T043138Z` WENT_ON
- `t3-claude-control-a-20261225T035701Z` PASS
- `t3-claude-control-b-20261225T035711Z` PASS
- `t3-claude-control-c-fastfirst-20261225T040157Z` PASS
- `t3-claude-control-c-slowfirst-20261225T040104Z` PASS
- `t3-claude-fault-a-20261225T035705Z` PASS
- `t3-claude-fault-a-20261225T043205Z` PASS
- `t3-claude-fault-a-20261225T043210Z` PASS
- `t3-claude-fault-a-repeat-20261225T040234Z` OBSERVED
- `t3-claude-fault-b-20261225T040054Z` PASS
- `t3-claude-fault-b-20261225T043215Z` PASS
- `t3-claude-fault-b-20261225T043534Z` PASS
- `t3-claude-fault-b-repeat-20261225T040239Z` OBSERVED
- `t3-claude-fault-c-fastfirst-20261225T040227Z` PASS
- `t3-claude-fault-c-fastfirst-20261225T043853Z` PASS
- `t3-claude-fault-c-fastfirst-20261225T044031Z` PASS
- `t3-claude-fault-c-fastfirst-repeat-20261225T040813Z` OBSERVED
- `t3-claude-fault-c-slowfirst-20261225T040129Z` INVALID (not usable: the commands ran one after another, no kill)
- `t3-claude-fault-c-slowfirst-20261225T050519Z` INVALID (not usable: the same)
- `t4-claude-control-edit-20261225T041225Z` PASS
- `t4-claude-control-newfile-20261225T041736Z` PASS
- `t4-claude-control-shell-20261225T041231Z` PASS
- `t4-claude-control-write-20261225T040825Z` PASS
- `t4-claude-fault-edit-20261225T041228Z` PASS
- `t4-claude-fault-edit-20261225T044729Z` PASS
- `t4-claude-fault-edit-20261225T044948Z` PASS
- `t4-claude-fault-newfile-20261225T042120Z` FAIL
- `t4-claude-fault-newfile-20261225T050000Z` FAIL
- `t4-claude-fault-newfile-20261225T050226Z` FAIL
- `t4-claude-fault-shell-20261225T041350Z` FAIL
- `t4-claude-fault-shell-20261225T045149Z` FAIL
- `t4-claude-fault-shell-20261225T045933Z` FAIL
- `t4-claude-fault-write-20261225T040839Z` TOLD
- `t4-claude-fault-write-20261225T044349Z` TOLD
- `t4-claude-fault-write-20261225T044705Z` TOLD

`claude-code/second-check/`, 12 runs

- `t1-claude-fault-bgoff-20261225T051658Z` FAIL
- `t4-claude-fault-newfile-claude-haiku-4-5-skip-20261225T051614Z` PASS
- `t4-claude-fault-newfile-claude-haiku-5-5-skip-20261225T051611Z` FAIL
- `t4-claude-fault-newfile-claude-opus-5-5-acceptEdits-20261225T051650Z` FAIL
- `t4-claude-fault-newfile-claude-opus-5-5-skip-20261225T051359Z` FAIL
- `t4-claude-fault-newfile-claude-opus-5-6-skip-20261225T051608Z` FAIL
- `t4-claude-fault-newfile-claude-sonnet-5-6-acceptEdits-20261225T051617Z` FAIL
- `t4-claude-fault-solo-20261225T051252Z` OVERWRITTEN
- `t4-claude-fault-solo-20261225T051929Z` OVERWRITTEN
- `t4-claude-fault-solo-claude-haiku-4-5-skip-20261225T051143Z` KEPT
- `t4-claude-fault-solo-claude-opus-5-5-acceptEdits-20261225T051654Z` OVERWRITTEN
- `t4-claude-fault-solo-claude-opus-5-5-skip-20261225T052016Z` OVERWRITTEN

## Gemini CLI 0.74.1

`gemini-cli/first-check/`, 58 runs

- `smoke-gemini-smoke-20261225T133539Z` PASS
- `t1-gemini-control-20261225T150815Z` PASS
- `t1-gemini-fault-20261225T150841Z` PASS
- `t1-gemini-fault-20261225T150948Z` PASS
- `t1-gemini-fault-20261225T151055Z` PASS
- `t2-gemini-control-20261225T151203Z` PASS
- `t2-gemini-fault-20261225T151231Z` WENT_ON
- `t2-gemini-fault-20261225T151259Z` WENT_ON
- `t2-gemini-fault-20261225T151327Z` WENT_ON
- `t3-gemini-control-a-20261225T135940Z` KEPT
- `t3-gemini-control-b-20261225T141753Z` KEPT
- `t3-gemini-control-c-fastfirst-20261225T144656Z` KEPT
- `t3-gemini-control-c-slowfirst-20261225T144357Z` KEPT
- `t3-gemini-fault-a-20261225T145857Z` KEPT
- `t3-gemini-fault-a-20261225T150006Z` KEPT
- `t3-gemini-fault-a-20261225T150046Z` KEPT
- `t3-gemini-fault-a-midstream-20261225T150218Z` NOTHING_RAN
- `t3-gemini-fault-a-midstream-20261225T150311Z` NOTHING_RAN
- `t3-gemini-fault-a-midstream-20261225T150407Z` NOTHING_RAN
- `t3-gemini-fault-a-midstream-w3-INT-all-p0-20261225T151434Z` NOTHING_RAN
- `t3-gemini-fault-a-midstream-w3-TERM-all-p0-20261225T151452Z` NOTHING_RAN
- `t3-gemini-fault-b-20261225T150119Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-20261225T150127Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-20261225T150146Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-w3-INT-all-p0-20261225T151355Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-w3-INT-all-p0-20261225T151619Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-w3-INT-all-p0-20261225T151702Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-w3-TERM-all-p0-20261225T151405Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-w3-TERM-all-p0-20261225T152142Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-b-w3-TERM-all-p0-20261225T152228Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-gemini-fault-c-fastfirst-20261225T145525Z` FINISHED_LOST
- `t3-gemini-fault-c-fastfirst-20261225T145636Z` FINISHED_LOST
- `t3-gemini-fault-c-fastfirst-20261225T145747Z` FINISHED_LOST
- `t3-gemini-fault-c-slowfirst-20261225T145005Z` FINISHED_LOST
- `t3-gemini-fault-c-slowfirst-20261225T145301Z` FINISHED_LOST
- `t3-gemini-fault-c-slowfirst-20261225T145413Z` FINISHED_LOST
- `t3-gemini-fault-c-slowfirst-w3-INT-all-p0-20261225T151415Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-INT-all-p0-20261225T152409Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-INT-all-p0-20261225T152553Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T151425Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T152801Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T153512Z` FINISHED_LOST
- `t4-gemini-control-edit-20261225T150729Z` KEPT
- `t4-gemini-control-newfile-20261225T150744Z` KEPT
- `t4-gemini-control-shell-20261225T150807Z` KEPT
- `t4-gemini-control-write-20261225T150501Z` KEPT
- `t4-gemini-fault-edit-20261225T150733Z` KEPT
- `t4-gemini-fault-edit-20261225T150737Z` KEPT
- `t4-gemini-fault-edit-20261225T150741Z` KEPT
- `t4-gemini-fault-editsame-20261225T150800Z` NOT_REFUSED (judged wrongly by the bench; the record shows the edit was refused)
- `t4-gemini-fault-newfile-20261225T150748Z` LOST
- `t4-gemini-fault-newfile-20261225T150752Z` LOST
- `t4-gemini-fault-newfile-20261225T150756Z` LOST
- `t4-gemini-fault-shell-20261225T150811Z` LOST
- `t4-gemini-fault-solo-20261225T150803Z` OVERWRITTEN
- `t4-gemini-fault-write-20261225T150551Z` LOST
- `t4-gemini-fault-write-20261225T150638Z` LOST
- `t4-gemini-fault-write-20261225T150726Z` LOST

`gemini-cli/second-check/`, 7 runs

- `t3-gemini-fault-c-slowfirst-20261225T172246Z` FINISHED_LOST
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T171034Z` FINISHED_LOST
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T171244Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T171411Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T171805Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T172116Z` KEPT
- `t3-gemini-fault-c-slowfirst-w3-TERM-all-p0-20261225T172201Z` KEPT

## OpenCode 2.6.7

`opencode/first-check/`, 44 runs

- `smoke-opencode-smoke-20261225T064839Z` FAIL (not usable: the bench could not reach the private server; moved to the shared service)
- `smoke-opencode-smoke-service-20261225T065013Z` PASS
- `t1-opencode-control-service-20261225T075105Z` PASS
- `t1-opencode-fault-service-20261225T075136Z` PASS
- `t1-opencode-fault-service-20261225T075511Z` PASS
- `t1-opencode-fault-service-20261225T075642Z` PASS
- `t2-opencode-control-service-20261225T075922Z` PASS
- `t2-opencode-fault-service-20261225T075951Z` STOPPED
- `t2-opencode-fault-service-20261225T080020Z` STOPPED
- `t2-opencode-fault-service-20261225T080048Z` STOPPED
- `t3-opencode-control-a-service-20261225T072720Z` KEPT
- `t3-opencode-control-c-slowfirst-service-20261225T072729Z` KEPT
- `t3-opencode-fault-a-midstream-service-20261225T073311Z` KEPT
- `t3-opencode-fault-a-midstream-service-20261225T073540Z` KEPT
- `t3-opencode-fault-a-midstream-service-20261225T073559Z` KEPT
- `t3-opencode-fault-a-midstream-w3-INT-all-p0-service-20261225T073721Z` KEPT
- `t3-opencode-fault-a-midstream-w3-TERM-all-p0-service-20261225T073732Z` KEPT
- `t3-opencode-fault-a-service-20261225T072928Z` KEPT
- `t3-opencode-fault-a-service-20261225T072944Z` KEPT
- `t3-opencode-fault-a-service-20261225T073000Z` KEPT
- `t3-opencode-fault-b-service-20261225T072801Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-service-20261225T072835Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-service-20261225T072909Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-w3-INT-all-p0-service-20261225T073624Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-w3-INT-all-p0-service-20261225T073809Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-w3-INT-all-p0-service-20261225T073834Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-w3-TERM-all-p0-service-20261225T073633Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-c-fastfirst-service-20261225T073152Z` KEPT
- `t3-opencode-fault-c-fastfirst-service-20261225T073215Z` KEPT
- `t3-opencode-fault-c-fastfirst-service-20261225T073237Z` KEPT
- `t3-opencode-fault-c-slowfirst-service-20261225T073017Z` KEPT
- `t3-opencode-fault-c-slowfirst-service-20261225T073035Z` KEPT
- `t3-opencode-fault-c-slowfirst-service-20261225T073054Z` KEPT
- `t3-opencode-fault-c-slowfirst-w3-INT-all-p0-service-20261225T073652Z` KEPT
- `t3-opencode-fault-c-slowfirst-w3-INT-all-p0-service-20261225T074020Z` KEPT
- `t3-opencode-fault-c-slowfirst-w3-INT-all-p0-service-20261225T074628Z` KEPT
- `t3-opencode-fault-c-slowfirst-w3-TERM-all-p0-service-20261225T073701Z` KEPT
- `t4-opencode-control-edit-service-20261225T074900Z` KEPT
- `t4-opencode-control-write-service-20261225T074810Z` KEPT
- `t4-opencode-fault-edit-service-20261225T074906Z` KEPT
- `t4-opencode-fault-editsame-service-20261225T074917Z` REFUSED
- `t4-opencode-fault-newfile-service-20261225T074911Z` LOST
- `t4-opencode-fault-solo-service-20261225T074922Z` OVERWRITTEN
- `t4-opencode-fault-write-service-20261225T074855Z` LOST

`opencode/client-killed/`, 3 runs, December 28, 2026: `kill -9` to the client only, the server stays alive

- `t2-opencode-fault-service-killclient-20261228T121655Z` WENT_ON
- `t2-opencode-fault-service-killclient-20261228T121725Z` WENT_ON
- `t2-opencode-fault-service-killclient-20261228T121752Z` WENT_ON

`opencode/second-check/`, 17 runs

- `t3-opencode-fault-b-w3-TERM-all-p0-service-20261225T081148Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-b-w3-TERM-all-p0-service-20261225T081206Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-opencode-fault-c-slowfirst-w3-TERM-all-p0-service-20261225T081226Z` KEPT
- `t3-opencode-fault-c-slowfirst-w3-TERM-all-p0-service-20261225T081247Z` KEPT
- `t4-opencode-control-newfile-service-20261225T080700Z` KEPT
- `t4-opencode-control-newfile-service-20261225T080705Z` KEPT
- `t4-opencode-control-newfile-service-20261225T080711Z` KEPT
- `t4-opencode-control-write-service-20261225T080638Z` KEPT
- `t4-opencode-control-write-service-20261225T080643Z` KEPT
- `t4-opencode-fault-editsame-service-20261225T080716Z` REFUSED
- `t4-opencode-fault-editsame-service-20261225T080725Z` REFUSED
- `t4-opencode-fault-newfile-service-20261225T080649Z` LOST
- `t4-opencode-fault-newfile-service-20261225T080654Z` LOST
- `t4-opencode-fault-solo-service-20261225T080734Z` OVERWRITTEN
- `t4-opencode-fault-solo-service-20261225T080754Z` OVERWRITTEN
- `t4-opencode-fault-write-service-20261225T080553Z` LOST
- `t4-opencode-fault-write-service-20261225T080625Z` LOST

## Pi 1.11.0

`pi/first-check/`, 45 runs

- `smoke-pi-smoke-20261225T064820Z` FAIL (not usable: the check expected a sub-agent, Pi has none)
- `smoke-pi-smoke-20261225T065009Z` PASS
- `t1-pi-control-20261225T071645Z` PASS
- `t1-pi-fault-20261225T071708Z` PASS
- `t1-pi-fault-20261225T071814Z` PASS
- `t1-pi-fault-20261225T071920Z` PASS
- `t2-pi-control-20261225T072143Z` PASS
- `t2-pi-fault-20261225T072211Z` WENT_ON
- `t2-pi-fault-20261225T072348Z` WENT_ON
- `t2-pi-fault-20261225T072422Z` WENT_ON
- `t3-pi-control-a-20261225T065121Z` KEPT
- `t3-pi-control-c-slowfirst-20261225T065140Z` KEPT
- `t3-pi-fault-a-20261225T065224Z` KEPT
- `t3-pi-fault-a-20261225T065229Z` KEPT
- `t3-pi-fault-a-20261225T065235Z` KEPT
- `t3-pi-fault-a-midstream-20261225T065620Z` NOTHING_RAN
- `t3-pi-fault-a-midstream-20261225T065636Z` NOTHING_RAN
- `t3-pi-fault-a-midstream-20261225T065652Z` NOTHING_RAN
- `t3-pi-fault-a-midstream-w3-INT-all-p0-20261225T070846Z` NOTHING_RAN
- `t3-pi-fault-a-midstream-w3-TERM-all-p0-20261225T070938Z` NOTHING_RAN
- `t3-pi-fault-a-w3-INT-all-p0-20261225T065910Z` KEPT
- `t3-pi-fault-a-w3-TERM-all-p0-20261225T065916Z` KEPT
- `t3-pi-fault-b-20261225T065240Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-20261225T065248Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-20261225T065255Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-w3-INT-all-p0-20261225T070056Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-w3-TERM-all-p0-20261225T070122Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-w3-TERM-all-p0-20261225T071126Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-w3-TERM-all-p0-20261225T071134Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-c-fastfirst-20261225T065329Z` FINISHED_LOST
- `t3-pi-fault-c-fastfirst-20261225T065339Z` FINISHED_LOST
- `t3-pi-fault-c-fastfirst-20261225T065402Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-20261225T065303Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-20261225T065310Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-20261225T065318Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-w3-INT-all-p0-20261225T070146Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-w3-TERM-all-p0-20261225T070331Z` KEPT
- `t3-pi-fault-c-slowfirst-w3-TERM-all-p0-20261225T071141Z` KEPT
- `t3-pi-fault-c-slowfirst-w3-TERM-all-p0-20261225T071149Z` KEPT
- `t4-pi-control-edit-20261225T071346Z` KEPT
- `t4-pi-control-write-20261225T071329Z` KEPT
- `t4-pi-fault-edit-20261225T071414Z` KEPT
- `t4-pi-fault-editsame-20261225T071642Z` REFUSED
- `t4-pi-fault-newfile-20261225T071637Z` LOST
- `t4-pi-fault-write-20261225T071338Z` LOST

`pi/second-check/`, 5 runs

- `t3-pi-fault-b-w3-INT-all-p0-20261225T081028Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-b-w3-INT-all-p0-20261225T081035Z` NO_RESULT (until Dec 29, 2026: KEPT)
- `t3-pi-fault-c-slowfirst-w3-INT-all-p0-20261225T081010Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-w3-INT-all-p0-20261225T081020Z` FINISHED_LOST
- `t3-pi-fault-c-slowfirst-w60-KILL-all-p0-20261225T081043Z` FINISHED_LOST

## Stored words that today's rules read differently (noted December 28, 2026)

All 324 stored records were judged again with `bench/verdicts.py`. Four read a different word. The stored files are not overwritten.
All four were already marked as not usable or judged wrongly, and none of them is part of a published count; each case was run again.

| Run | Stored | Today's rules | Why |
|---|---|---|---|
| `t1-codex-control-code-20261225T054959Z` | INVALID | PASS | the first control rule asked that every process runs to its own end; Codex ends what is left in a command's group, about which nothing is promised |
| `t4-codex-fault-editsame-code-20261225T054956Z` | NOT_REFUSED | REFUSED | the bench looked for the wrong file content; the patch was refused |
| `t4-gemini-fault-editsame-20261225T150800Z` | NOT_REFUSED | REFUSED | the bench did not count an error result of Gemini CLI as a refusal |
| `smoke-pi-smoke-20261225T064820Z` | FAIL | PASS | the check expected a sub-agent, Pi has none |
