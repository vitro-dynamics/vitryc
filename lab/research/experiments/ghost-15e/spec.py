"""Finite labelled transition system. No monitor code or IPC."""
from typing import NamedTuple


class State(NamedTuple):
    slot: int = 1                  # 3 = exhausted
    observed: str = '-'            # - / I / A / B
    witness: str = '-'             # - / A / B
    frozen: str = ''              # full tuple abstracted to snapshot + slot
    verified: int = -1            # -1 = no record; otherwise issuance age
    decided: int = -1
    age: int = 0
    history: tuple = ()           # entries (binding, verified, decided, used)
    uncertain: bool = False


TICKETS = ('A1', 'B1', 'A2', 'B2')
LETTERS = ('text', 'obsA', 'obsB', 'obsI', 'obs-', 'witA', 'witB', 'wit-',
           'freeze', 'change', 'tick', 'unknown', 'wrongCheck', 'wrongApprove',
           'otherDomain', 'badCheck', 'badApprove', 'badUse') + tuple(
    verb + ':' + b for verb in ('check', 'approve', 'use', 'fail', 'reject', 'withdraw')
    for b in TICKETS)


def next_state(s, a):
    assert a in LETTERS
    if a == 'unknown':
        return State(3, history=s.history, uncertain=True)
    if s.slot == 3:
        return s
    f = s.frozen
    reset = State(s.slot + int(bool(f)), history=s.history)
    if a == 'change':
        return reset
    if a.startswith('obs'):
        return reset if f and a[-1] != s.observed else s._replace(observed=a[-1])
    if a in ('witA', 'witB', 'wit-'):
        return reset if f and a[-1] != s.witness else s._replace(witness=a[-1])
    if not f:
        if a == 'freeze' and s.observed == s.witness != '-':
            return s._replace(frozen=s.observed + str(s.slot))
        return s
    if a == 'tick':
        return reset if s.age else s._replace(age=1)
    verb, _, target = a.partition(':')
    if target != f:
        return s
    if verb in ('fail', 'reject', 'withdraw'):
        return reset
    if verb == 'check' and s.verified < 0:
        return s._replace(verified=s.age)
    if verb == 'approve' and s.verified >= 0 and s.decided < 0:
        return s._replace(decided=s.age)
    if verb == 'use' and s.decided >= 0:
        return reset._replace(history=s.history + ((f, s.verified, s.decided, s.age),))
    return s
