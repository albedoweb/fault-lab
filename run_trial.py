#!/usr/bin/env python3
"""run_trial.py: one run of one trial.* scenario (trials/PLAN.md). The old cells are run by run_cell.py, not here.

    FAULT_LAB=<lab of that system> python3 run_trial.py --test pipe --system paperclip [--variant limit] [--control devnull]
"""
import argparse
import os
import signal
import sys
import traceback

REPO = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, 'trials'))
import common  # noqa: E402
import plans  # noqa: E402
import verdict  # noqa: E402

ADAPTERS = {'paperclip': 'paperclip', 'puppetmaster': 'puppetmaster', 'hermes-kanban': 'hermes_kanban'}
MODULES = {'paperclip': 'pc', 'puppetmaster': 'pm', 'hermes-kanban': 'hk'}


HARD_LIMIT_S = 1200  # no run lasts longer; the cleanup in the drivers' `finally` blocks still happens


class HardLimit(Exception):
    pass


def over(num, frame):
    raise HardLimit('the run passed %d s' % HARD_LIMIT_S)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--test', required=True, choices=sorted(plans.TABLES))
    ap.add_argument('--system', required=True, choices=sorted(ADAPTERS))
    ap.add_argument('--variant', default='')
    ap.add_argument('--control', default='')
    a = ap.parse_args(argv)
    try:
        plan = plans.plan(a.test, a.system, a.variant, a.control)
    except ValueError as e:
        raise SystemExit(str(e))
    lab = os.environ.get('FAULT_LAB')
    if not lab:
        raise SystemExit('set FAULT_LAB to the lab directory of this system')
    if a.system == 'hermes-kanban' and not os.path.realpath(os.path.expanduser('~')).startswith(os.path.realpath(lab) + os.sep):
        # Hermes keeps one gateway lock per user, under HOME: a lab gateway must never see the user's own
        raise SystemExit('hermes-kanban runs only with a throwaway HOME inside FAULT_LAB (trials/run.sh)')
    os.environ.setdefault('FAULT_LAB_PINS', common.PINS)  # before an adapter is loaded: it reads it at import
    sys.path.insert(0, os.path.join(REPO, 'adapters', ADAPTERS[a.system]))
    module = __import__(MODULES[a.system])
    run = common.Run(os.path.abspath(lab), a.test, a.system, a.variant, a.control)
    facts, versions, notes = {}, {}, []
    signal.signal(signal.SIGALRM, over)
    signal.alarm(HARD_LIMIT_S)
    try:
        if a.test == 'pipe':
            facts, versions, notes = module.run_pipe(run, plan)
        elif a.test == 'freeze':
            facts, versions, notes = module.run_freeze(run, plan, a.control)
        else:
            facts, versions, notes = module.run_second(run, plan, a.control, a.variant)
    except Exception as e:  # harness failure: not a result
        facts['harness_error'] = repr(e)
        notes.append(traceback.format_exc()[-2000:])
    finally:
        signal.alarm(0)
    judge = getattr(verdict, a.test)
    try:
        out = judge(facts)
    except KeyError as e:
        out = {'verdict': 'NOT_USABLE', 'reasons': ['missing fact %s' % e]}
    run.finish(facts, out, versions, plan, notes)
    return 0


if __name__ == '__main__':
    sys.exit(main())
