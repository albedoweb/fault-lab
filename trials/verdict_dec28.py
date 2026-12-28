"""The corrected reading of trials/verdict.py, December 28, 2026. verdict.py stays as it ran.

In the control with the first coordinator killed, verdict.py reads NOT_USABLE when the second command then does nothing.
That is what the system did, so here it is a FAIL. No stored run reads differently."""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    'trial_verdict_as_it_ran', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'verdict.py'))
as_it_ran = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(as_it_ran)
pipe, freeze = as_it_ran.pipe, as_it_ran.freeze


def second(f):
    if (f.get('control') and f.get('first_dead') and f.get('second_ran') and f.get('mid_step')
            and not f.get('harness_error') and not f.get('second_acted')):
        return {'verdict': 'FAIL', 'reasons': ['the command did nothing after the first was dead']}
    return as_it_ran.second(f)
