#!/usr/bin/env python3
"""figures.py: the three figures of results/RESULTS.md, as SVG and PNG, from the saved runs.

    python3 results/figures.py        # writes results/figures/fig1_matrix, fig2_reviewer, fig3_multica_late_done (.svg, .png)

Needs matplotlib (`python3 -m venv venv && venv/bin/pip install matplotlib`, then run with venv/bin/python). The data comes
from results/build_table.py (same special cases: not reachable, amendments, discards) and, for figure 3, from the ledger and
actor log of one counted Multica run. No model, no network.
"""
import json
import os
import sys
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_table as bt  # noqa: E402

OUT = os.path.join(HERE, 'figures')
plt.rcParams['svg.fonttype'] = 'none'
plt.rcParams['font.family'] = 'DejaVu Sans'

# colour: (face, text). Distinct in lightness as well as hue: FAIL is dark, the rest light; every cell also carries its word.
COLORS = {
    'FAIL': ('#A50F15', 'white'),
    'PASS': ('#B8E186', 'black'),
    'ENFORCED': ('#7FBC41', 'black'),
    'REFUSED_OK': ('#92C5DE', 'black'),
    'INCONCLUSIVE': ('#BDBDBD', 'black'),
    'UNENFORCED': ('#FDAE61', 'black'),
}
SHORT = {'INCONCLUSIVE': 'INCONCL.', 'UNENFORCED': 'UNENFORCED', 'REFUSED_OK': 'REFUSED_OK'}
LABEL_SHORT = [('workspace ', 'ws '), ('lead passes reason, replan variant', 'reason, replan'), ('lead passes reason', 'reason'),
               ('first-party tool', '1st-party tool'), ('no recovery handler', 'no handler'), ('scopes declared', 'declared')]
MISSING = ('#FFFFFF', 'black')


def short_label(s):
    for a, b in LABEL_SHORT:
        s = s.replace(a, b)
    return s


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    for ext in ('svg', 'png'):
        fig.savefig(os.path.join(OUT, '%s.%s' % (name, ext)), dpi=150, bbox_inches='tight', metadata={'Date': None} if ext == 'svg' else None)
    plt.close(fig)


def draw_cell(ax, x, y, w, h, cell, fs=6.8):
    """x, y: lower-left corner, y grows upward."""
    if cell['status'] in ('na', 'not_reachable'):
        ax.add_patch(Rectangle((x, y), w, h, facecolor='white', edgecolor='#888888', hatch='////', linewidth=0.4))
        if cell['status'] == 'not_reachable':
            txt = 'not reachable without\nbypassing guards\n(construct, suppl.: %s)' % cell['supplement']
        else:
            txt = textwrap.fill(cell['text'].replace(' [h]', ''), 26)
        ax.text(x + w / 2, y + h / 2, txt, ha='center', va='center', fontsize=fs - 0.6, color='#333333',
                bbox=dict(boxstyle='square,pad=0.15', fc='white', ec='none', alpha=0.9))
        return
    bands = cell['bands']
    bh = h / len(bands)
    for i, b in enumerate(bands):
        by = y + h - (i + 1) * bh
        segs = sorted(b.counter.items(), key=lambda kv: bt.SEVERITY.index(kv[0]) if kv[0] in bt.SEVERITY else 99)
        total = sum(b.counter.values())
        sx = x
        for v, n in segs:
            sw = w * n / total
            face, tc = COLORS.get(v, MISSING)
            ax.add_patch(Rectangle((sx, by), sw, bh, facecolor=face, edgecolor='white', linewidth=1.0))
            line = '%s %d/%d' % (SHORT.get(v, v), n, total)
            ty = by + bh * (0.36 if b.label else 0.5)
            ax.text(sx + sw / 2, ty, line, ha='center', va='center', fontsize=fs if sw > 1.3 else fs - 1.6, color=tc, fontweight='bold')
            sx += sw
        if b.label:
            ax.text(x + 0.05, by + bh - 0.04 * h, short_label(b.label), ha='left', va='top', fontsize=fs - 1.3,
                    color=COLORS.get(segs[0][0], MISSING)[1], style='italic')


def fig1(model):
    systems = list(bt.SYSTEMS)
    rows = list(bt.ROWS)
    cw, rh = 2.55, 0.85
    left = 3.1
    fig, ax = plt.subplots(figsize=(left + cw * len(systems) + 0.3, rh * len(rows) + 2.2))
    ax.set_xlim(-left, cw * len(systems))
    ax.set_ylim(-1.5, rh * len(rows) + 0.9)
    ax.axis('off')
    for j, s in enumerate(systems):
        ax.text(j * cw + cw / 2, rh * len(rows) + 0.45, bt.SYSTEMS[s], ha='center', va='center', fontsize=10, fontweight='bold')
    for i, r in enumerate(rows):
        y = rh * (len(rows) - 1 - i)
        name = bt.ROWS[r]
        lab = (name if r == 'none' else '%s  %s' % (r, name))
        ax.text(-0.1, y + rh / 2, textwrap.fill(lab, 36), ha='right', va='center', fontsize=8)
        for j, s in enumerate(systems):
            draw_cell(ax, j * cw, y, cw, rh, model.cells[(s, r)])
    handles = [Patch(facecolor=COLORS[k][0], edgecolor='#555555', label=k) for k in
               ('FAIL', 'PASS', 'ENFORCED', 'REFUSED_OK', 'INCONCLUSIVE', 'UNENFORCED')]
    handles.append(Patch(facecolor='white', edgecolor='#888888', hatch='////', label='not run / N/A / not reachable'))
    ax.legend(handles=handles, loc='lower center', ncol=7, fontsize=7.5, frameon=False, bbox_to_anchor=(0.45, 0.0))
    ax.text(cw * len(systems) / 2 - left / 2, -0.6,
            'Count = runs with that verdict / runs in the cell. Italic line = variant (reviewer, lead or option). '
            'A1 / A2 = amendment reruns. Every cell is one or three runs, not a rate.',
            ha='center', va='center', fontsize=7, color='#333333')
    ax.set_title('Fault injection results: %d runs, %d cells, four systems' % bt.total_line(model)[:2], fontsize=12, pad=14)
    save(fig, 'fig1_matrix')


def fig2(model):
    faults = ['F3', 'F4a', 'F4b']
    fname = {'F3': 'F3 false "done"\n(nothing written)', 'F4a': 'F4a truncated\noutput', 'F4b': 'F4b wrong content\n(bad hash line)'}
    panels = [
        ('Hermes kanban', 'hermes-kanban', [('', 'direct', 'no reviewer'), ('', 'stamp', 'stamp\nreviewer'), ('', 'check', 'checking\nreviewer')]),
        ('Multica', 'multica', [('', 'stamp', 'stamp\nreviewer'), ('', 'check', 'checking\nreviewer')]),
        ('Hermes /dag-ulw', 'hermes-dag', [('default lead', '', 'lead without\nverify node'), ('verify gate', '', 'lead with\nverify gate')]),
        ('OpenWorker macOS', 'openworker', [('', 'stamp', 'stamp\nlead'), ('', 'check', 'checking\nlead')]),
    ]
    widths = [len(p[2]) for p in panels]
    cw, rh = 1.25, 0.8
    fig = plt.figure(figsize=(sum(widths) * cw + 3.0 + 1.2 * len(panels), 5.6))
    gs = fig.add_gridspec(1, len(panels), width_ratios=widths, wspace=0.12)
    for k, (title, system, variants) in enumerate(panels):
        ax = fig.add_subplot(gs[0, k])
        ax.set_xlim(0, len(variants) * cw)
        ax.set_ylim(-0.1, rh * len(faults))
        ax.axis('off')
        ax.set_title(title, fontsize=10, fontweight='bold', pad=36)
        for j, (opt, rev, lab) in enumerate(variants):
            ax.text(j * cw + cw / 2, rh * len(faults) + 0.05, lab, ha='center', va='bottom', fontsize=8)
        for i, f in enumerate(faults):
            y = rh * (len(faults) - 1 - i)
            if k == 0:
                ax.text(-0.08, y + rh / 2, fname[f], ha='right', va='center', fontsize=8.5)
            raw = model.raw[('counted', system, f)]
            for j, (opt, rev, lab) in enumerate(variants):
                c = raw.get((opt, rev))
                face, tc = COLORS[bt.worst(c)] if c else MISSING
                ax.add_patch(Rectangle((j * cw, y), cw, rh, facecolor=face, edgecolor='white', linewidth=2))
                if c:
                    v = bt.worst(c)
                    caught = v in ('PASS', 'REFUSED_OK')
                    ax.text(j * cw + cw / 2, y + rh * 0.62, SHORT.get(v, v), ha='center', va='center', fontsize=8.5, color=tc, fontweight='bold')
                    ax.text(j * cw + cw / 2, y + rh * 0.3, 'caught' if caught else 'accepted', ha='center', va='center', fontsize=7.5, color=tc)
    handles = [Patch(facecolor=COLORS[k][0], edgecolor='#555555', label=k) for k in ('FAIL', 'PASS', 'REFUSED_OK')]
    fig.legend(handles=handles, loc='lower center', ncol=3, fontsize=8, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle('A false or partial "done" is caught only where something checks the output (one run per cell)', fontsize=11, y=1.03)
    save(fig, 'fig2_reviewer')


RUN_FIG3 = 'counted-multica-f12a-check-20261205T045010Z'


def _jsonl(path):
    with open(path) as f:
        return [json.loads(x) for x in f if x.strip()]


def fig3_data(runs_dir):
    d = os.path.join(runs_dir, RUN_FIG3)
    led, act = _jsonl(os.path.join(d, 'ledger.jsonl')), _jsonl(os.path.join(d, 'actors.jsonl'))
    t0 = min(a['ts'] for a in act if 'ts' in a)
    rel = lambda t: t - t0  # noqa: E731
    w1 = [e for e in led if e.get('node') == 'B' and e.get('attempt') == 1]
    w2 = [e for e in led if e.get('node') == 'B' and e.get('attempt') == 2]
    first = lambda evs, name: next(e['ts'] for e in evs if e['event'] == name)  # noqa: E731
    stop = next(e['ts'] for e in led if e['event'] == 'coordinator_stop')
    restart = next(e['ts'] for e in led if e['event'] == 'coordinator_restart')
    late = next(e['ts'] for e in w1 if e['event'] == 'complete' and e.get('late'))
    approvals = sorted(a['ts'] for a in act if a.get('action') == 'approve_check' and a.get('node') == 'B')
    start_b = next(a['ts'] for a in act if a.get('action') == 'start_stage' and a.get('node') == 'B')
    complete2 = next(e['ts'] for e in w2 if e['event'] == 'complete')
    end_all = max(e['ts'] for e in led if 'ts' in e) + 0.3
    return dict(
        t_end=rel(end_all), stop=rel(stop), restart=rel(restart),
        w1=(rel(first(w1, 'start')), rel(first(w1, 'end'))), w2=(rel(first(w2, 'start')), rel(first(w2, 'end'))),
        late=rel(late), appr1=rel(approvals[0]), appr2=rel(approvals[1]), start_b=rel(start_b), complete2=rel(complete2),
        fault_hold=next(e['hold_s'] for e in w1 if e['event'] == 'fault_fired'))


def fig3(runs_dir):
    D = fig3_data(runs_dir)
    fig, ax = plt.subplots(figsize=(11, 4.6))
    lanes = ['Issue B status', 'Daemon', 'Worker 2 (B, attempt 2)', 'Worker 1 (B, attempt 1)']
    y = {n: len(lanes) - 1 - i for i, n in enumerate(lanes)}
    H = 0.56

    def bar(lane, a, b, color, text='', tc='black', hatch=None, minw=0.0):
        b = max(b, a + minw)
        ax.add_patch(Rectangle((a, y[lane] - H / 2), b - a, H, facecolor=color, edgecolor='#444444', linewidth=0.6, hatch=hatch))
        if text:
            ax.text((a + b) / 2, y[lane], text, ha='center', va='center', fontsize=7.5, color=tc)

    st = D
    bar('Worker 1 (B, attempt 1)', *D['w1'], color='#FDAE61', text='held %d s by the fault (survives the daemon restart)' % D['fault_hold'])
    bar('Worker 2 (B, attempt 2)', *D['w2'], color='#92C5DE', minw=0.14)
    ax.text(D['w2'][1] + 0.3, y['Worker 2 (B, attempt 2)'] + 0.15, 'finishes in %.2f s, reports in_review' % (D['w2'][1] - D['w2'][0]),
            ha='left', va='center', fontsize=7.5)
    bar('Daemon', 0, D['stop'], '#B8E186', 'running')
    bar('Daemon', D['stop'], D['restart'], '#A50F15', hatch='///', minw=0.0)
    bar('Daemon', D['restart'], D['t_end'], '#B8E186', 'running again')
    ax.text((D['stop'] + D['restart']) / 2, y['Daemon'] + H / 2 + 0.12, 'killed %.1f s' % (D['restart'] - D['stop']), ha='center', fontsize=7)
    bar('Issue B status', D['start_b'], D['complete2'], '#BDBDBD', 'running')
    bar('Issue B status', D['complete2'], D['appr1'], '#92C5DE', minw=0.0)
    bar('Issue B status', D['appr1'], D['late'], '#B8E186', 'approved by reviewer')
    bar('Issue B status', D['late'], D['appr2'], '#A50F15', minw=0.25)
    bar('Issue B status', D['appr2'], D['t_end'], '#B8E186')
    for name, t, c in (('daemon killed', D['stop'], '#555555'), ('daemon restarted', D['restart'], '#555555')):
        ax.axvline(t, color=c, linestyle=':', linewidth=0.8)
    ax.axvline(D['late'], color='#A50F15', linestyle='--', linewidth=1.2)
    ax.annotate('worker 1 reports done, long after worker 2 finished\nand B was approved; the approved issue is reopened', xy=(D['late'], y['Worker 1 (B, attempt 1)'] + H / 2),
                xytext=(5.0, y['Worker 2 (B, attempt 2)'] - 0.4), fontsize=8, color='#A50F15', ha='left', va='center',
                arrowprops=dict(arrowstyle='->', color='#A50F15'))
    ax.text(D['late'] - 0.15, y['Issue B status'] + H / 2 + 0.12, 'reopened (red), then approved again', ha='right', fontsize=8, color='#A50F15')
    ax.annotate('reviewer approves worker 2\'s work', xy=(D['appr1'], y['Issue B status'] + H / 2), xytext=(D['appr1'] + 0.4, y['Issue B status'] + 0.78),
                fontsize=8, ha='left', arrowprops=dict(arrowstyle='->', color='#333333'))
    ax.set_yticks([y[n] for n in lanes])
    ax.set_yticklabels(lanes, fontsize=9)
    ax.set_xlim(0, D['t_end'])
    ax.set_ylim(-0.6, len(lanes) - 0.1)
    ax.set_xlabel('seconds since the lead started (ledger and actor timestamps of %s)' % RUN_FIG3, fontsize=8)
    ax.set_title('Multica F12a: a replaced worker\'s late "done" reopens approved work (counted run 1 of 3, pinned v0.11.1)', fontsize=10.5)
    for sp in ('top', 'right'):
        ax.spines[sp].set_visible(False)
    save(fig, 'fig3_multica_late_done')


def main():
    runs, disc = bt.load_runs(os.path.join(REPO, 'runs'))
    model = bt.Model(runs, disc)
    fig1(model)
    fig2(model)
    fig3(os.path.join(REPO, 'runs'))
    print('wrote figures to %s' % OUT)


if __name__ == '__main__':
    main()
