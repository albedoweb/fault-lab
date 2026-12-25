"""What each trial variant sets. Everything not named here is the system's own default."""
HELPER_S = '180.5'          # test 1: the child's sleep (the .5 marks it as this lab's)
WATCH_AFTER_HELPER_S = 30   # test 1: keep watching after the child ended (late retries)

PIPE = {('paperclip', ''): {'timeoutSec': None}, ('paperclip', 'limit'): {'timeoutSec': 60},
        ('puppetmaster', ''): {},
        ('paperclip', 'group'): {'timeoutSec': None, 'group': True}, ('paperclip', 'grouplimit'): {'timeoutSec': 60, 'group': True},
        ('paperclip', 'groupwake'): {'timeoutSec': None, 'group': True, 'wake': True, 'linger': 20},
        ('paperclip', 'nodone'): {'timeoutSec': 60, 'group': True, 'nodone': True, 'linger': 90}}
PIPE_CONTROLS = {'devnull': 'devnull', 'nochild': 'none'}

# test 2: `freeze_s` = how long everything is stopped; `after_s` = how much of B's step is left at wake. B holds
# freeze_s + after_s, with and without the freeze, so the control takes the same wall-clock time.
FREEZE = {('puppetmaster', ''): {'freeze_s': 15, 'after_s': 6, 'env': {}},      # 3 x the 5 s lease
          ('puppetmaster', 'long'): {'freeze_s': 25, 'after_s': 2, 'env': {}},  # past the supervisor's 22 s recovery poll
          ('hermes-kanban', ''): {'freeze_s': 90, 'after_s': 6,                 # 3 x a lowered claim TTL
                                  'env': {'HERMES_KANBAN_CLAIM_TTL_SECONDS': '30'}}}

# test 3: B holds `hold_s`; the second coordinator starts `at_s` after B's hold began
SECOND = {('puppetmaster', 'flow'): {'hold_s': 15, 'at_s': 3}, ('puppetmaster', 'adopt'): {'hold_s': 15, 'at_s': 3},
          ('hermes-kanban', 'gateway'): {'hold_s': 30, 'at_s': 5},
          ('hermes-kanban', 'dispatch'): {'hold_s': 30, 'at_s': 5}}

TABLES = {'pipe': PIPE, 'freeze': FREEZE, 'second': SECOND}
CONTROLS = {'pipe': sorted(PIPE_CONTROLS), 'freeze': ['nofreeze'], 'second': ['dead']}


def plan(test, system, variant, control):
    """The settings of one run. Raises ValueError for a combination that is not built."""
    if (system, variant) not in TABLES.get(test, {}):
        raise ValueError('trial.%s is not built for %s variant %r' % (test, system, variant))
    if control and control not in CONTROLS[test]:
        raise ValueError('trial.%s has no control %r (only %s)' % (test, control, CONTROLS[test]))
    out = dict(TABLES[test][(system, variant)])
    if test == 'pipe':
        out.update(helper=PIPE_CONTROLS[control] if control else 'group' if out.get('group') else 'pipe', helper_s=HELPER_S)
    if test == 'freeze':
        out['hold_s'] = out['freeze_s'] + out['after_s']
    return out
