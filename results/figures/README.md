# Figures

Written by a Claude agent, 2026-12-05. Checked: the PNGs were opened and read after generation; the numbers come from `results/build_table.py` (same special cases as `RESULTS.md`).

Regenerate: `python3 results/figures.py` (needs matplotlib; if missing: `python3 -m venv venv && venv/bin/pip install matplotlib && venv/bin/python results/figures.py`). SVG and PNG are written here.

- `fig1_matrix`: all faults against all systems, one coloured cell per verdict with counts; cells that depend on reviewer or option are split into labelled bands. Data: every `counted-*` verdict (A2 re-verdicts applied), `amend1-*` reruns beside the counted result, discards excluded, four "not reachable" cells hatched with the construct verdict as small text.
- `fig2_reviewer`: F3, F4a, F4b by reviewer/lead variant per system, showing that only a checking reviewer (or a verify gate in /dag-ulw) catches a false or partial "done".
- `fig3_multica_late_done`: timeline of one counted Multica F12a run (`counted-multica-f12a-check-20261205T045010Z`, pinned v0.11.1) from its `ledger.jsonl` and `actors.jsonl`: worker 1 held by the fault, daemon killed and restarted, worker 2 finishes and the issue is approved, worker 1's late "done" reopens it. The issue-status lane is inferred from the reviewer's and workers' events, not read from a status log.
