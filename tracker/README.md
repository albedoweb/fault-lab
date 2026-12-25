# Findings table

One row per failure that has a public issue: where it was found, whether it is fixed, and on which version that was checked.
The table for reading is [`FINDINGS.md`](FINDINGS.md); `site/index.html` is the same as a web page, for
`faults.albedoweb.com`.

| File | What | How it changes |
|---|---|---|
| `findings.jsonl` | one line per failure: system, promise with its quote, issue, releases that claim a fix | by hand, when upstream says something new |
| `checks.jsonl` | one line per failure, version, date and kind of run, with every run folder | lines are only added, never edited |
| `releases.json` | newest release of each system | `python3 tracker/check_releases.py`, by hand |
| `cells.json` | one entry per tested cell of both rounds, from the records and logs; not on the site yet | `python3 tracker/cells.py` |
| `problems/` | the problem pages: names and classes (`problems.jsonl`, `classes.jsonl`), texts (`<slug>.md`), figures (`figures.json`) | by hand |
| `FINDINGS.md`, `site/` | the table and the problem pages; the site also has `robots.txt`, `sitemap.xml`, `CNAME` | `python3 tracker/build.py` |
| `site/problems/*/preview.png` | pictures for shared links | `python3 tracker/make_previews.py <chrome>`, after a change of a name or figure |

A row with `article_url: null` shows "none yet". When the article is out, fill in the address; the link text is `article_label`.

In a problem page, `[cases]` is replaced by the findings with that `problem`, and `[picture: ...]` by a figure. The look is in
`build.py` and `catalog.py` only.

The status is worked out from the checks and is written in no data file:

| Status | Meaning |
|---|---|
| Open | the last runs fail and no release claims a fix |
| Fix released | a release claims the fix, not run yet |
| Fixed, checked | the runs pass on a version with the fix |
| Fix incomplete | a release claims the fix, the runs still fail |
| Came back | passed on an older version, fails on a newer one |

In a check, `kind` is `counted` (part of a registered round), `later run` (after round 1, not counted) or `trial`. The `verdict` of a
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
