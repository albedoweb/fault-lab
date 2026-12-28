"""The corrected reading of verdict.py and verdict2.py, December 28, 2026. Both stay as they ran.

They read NOT_USABLE or UNCLEAR for some things that Gas City did, not my bench. Here those have words of their own, when the
harness reported no error. The published runs are die_ctl1 and die1 to die3; none reads differently."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verdict  # noqa: E402
import verdict2  # noqa: E402

DID = {'no step ran': 'NEVER_RAN', 'the step was not released': 'NOT_RELEASED', 'no second worker took B': 'NOT_TAKEN',
       'the old worker was not alive': 'OLD_STOPPED', 'done was not accepted and then sent again': 'NOT_RESENT'}


def _say(out, error):
    if out['verdict'] in ('NOT_USABLE', 'UNCLEAR') and not error and out['why'] and out['why'][0] in DID:
        return dict(out, verdict=DID[out['why'][0]])
    return out


def judge_first(run, case, error=None):
    return _say(verdict.judge(run, case, error), error)


def rules(case, led, actors, beads, error=None):
    return _say(verdict2.rules(case.rstrip('0123456789'), led, actors, beads, error), error)


def judge(run, case, error=None):
    return _say(verdict2.judge(run, case, error), error)
