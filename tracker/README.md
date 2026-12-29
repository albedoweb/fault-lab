# Findings table

One row per failure that has a public issue: where it was found, whether it is fixed, and on which version that was checked.
The table for reading is [`FINDINGS.md`](FINDINGS.md); `site/index.html` is the web page, for
`faults.albedoweb.com`.

| File | What | How it changes |
|---|---|---|
| `findings.jsonl` | one line per failure: system, promise with its quote, issue, releases that claim a fix; `platform` when the failure is about one platform, then only the checks there decide its status | by hand, when upstream says something new |
| `checks.jsonl` | one line per failure, version, date and kind of run, with every run folder | lines are only added, never edited |
| `reports_without_row.jsonl` | my public reports that have no row in the table yet; only the README of the repository shows them. One that gets a row leaves this file. `checked`: what a recheck in trial runs showed, printed as "My last check" | by hand |
| `releases.json` | newest release of each system | `python3 tracker/check_releases.py`, by hand |
| `cells.json` | one entry per tested cell of both rounds, from the records and logs, with its group (`group`: a result, a control, an extra test, my mistake, a later trial; only results are in the sums, see `amendments.md`, December 28) | `python3 tracker/cells.py` |
| `documented.json` | tests whose bad outcome the system's own text describes: the quoted line, its place at the version tested, the harm. Shown on the card and in the table; changes no result and no count | by hand, checked by the tests |
| `systems.json` | one entry per system: versions, cells by kind of failure, findings, promises, what was not tested | `python3 tracker/systems.py` |
| `systems.jsonl`, `names.py` | texts about the systems; plain names of failures and settings | by hand |
| `problems/` | the problem pages: names and classes (`problems.jsonl`, `classes.jsonl`), texts (`<slug>.md`) | by hand |
| `drawings.py`, `small.py` | the drawings of the problem pages; the small tiles of the home page | by hand |
| `squares.py` | the squares of all tested cells on the home page, with their cards | by hand |
| `look.py`, `look/` | menu, footer, styles, the two scripts of the home page, fonts with their licences; `MARK` in `look.py` chooses the look of a failure, `vermilion` or `tape` | by hand |
| `FINDINGS.md`, `site/`, the table in `../README.md` | the table; the home page (tests, types of failure, systems with their findings), one page per problem and one per system; the site also has `robots.txt`, `sitemap.xml`, `CNAME` | `python3 tracker/build.py` |
| `site/problems/*/preview.png` | pictures for shared links | `python3 tracker/make_previews.py <chrome>`, after a change of a name or figure |

A row with `article_url: null` shows "none yet". When the article is out, fill in the address; the link text is `article_label`.

A finding may have `problem: null` when no problem page fits; then `title` is its short name. `fault: null` means a test outside the
list F1 to F19 of the two rounds.

In a problem page, `[cases]` is replaced by the findings with that `problem`, and `[picture: ...]` by a drawing. The pages are put
together in `pages.py`. The build stops while a `[text: ...]` mark is left. After a change of a page, also run `node tests/site/mouse.mjs`
and `node tests/site/check.mjs`; they need Chrome.

The addresses `#table`, `#problems` and `#<id of a finding>` of the home page are linked from outside and must stay.

The status is worked out from the checks and is written in no data file:

| Status | Meaning |
|---|---|
| Open | the last runs fail and no release claims a fix |
| Fix released | a release claims the fix, not run yet |
| Fixed, checked | the runs pass on a version with the fix |
| Fix incomplete | a release claims the fix, the runs still fail |
| Came back | passed on an older version, fails on a newer one |

In a check, `kind` is `counted` (part of a registered round), `later run` (made after round 1, not counted) or `trial`. The `verdict` of a
run is the checker's word. `result` says whether this failure was seen. They differ in two places, and the check's `note` says why.

Not listed: trial runs made before the plan of a round was frozen, discarded runs, and the Multica runs on a build that is no
release ([`amendments.md`](../amendments.md), December 22).

New version run: add a line to `checks.jsonl`, run `check_releases.py` and `build.py`, then
`python3 -m unittest tests.test_tracker`.

## Web page

GitHub Pages serves branch `gh-pages`, which holds only the content of `tracker/site`. After a commit that changes the page:

```
python3 tracker/build.py --check
git fetch origin
git push origin "$(git commit-tree "$(git rev-parse HEAD:tracker/site)" -p origin/gh-pages -m "Publish the findings site"):refs/heads/gh-pages"
```

First time only, in this order: push `gh-pages`; in the repository settings, Pages, choose branch `gh-pages`, folder `/ (root)`,
custom domain `faults.albedoweb.com`; add the DNS record; when the certificate is ready, turn on "Enforce HTTPS".

| Type | Name | Target | Proxy | TTL |
|---|---|---|---|---|
| CNAME | `faults` | `albedoweb.github.io` | DNS only | Auto |
