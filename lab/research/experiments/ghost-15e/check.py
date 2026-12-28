"""Explore the least reachable fixed point. Assert relational safety on every edge."""
import json
from collections import Counter
from pathlib import Path
from spec import State, LETTERS, next_state, TICKETS


def invariant(s):
    assert s.slot in (1, 2, 3) and s.observed in ('-', 'I', 'A', 'B')
    assert s.witness in ('-', 'A', 'B') and s.age in (0, 1)
    assert not s.uncertain or s.slot == 3
    if s.slot == 3:
        assert not s.frozen and s.observed == s.witness == '-'
    if s.frozen:
        assert s.frozen in TICKETS and s.frozen == s.observed + str(s.slot)
        assert s.observed == s.witness
    else:
        assert s.verified == s.decided == -1 and not s.age
    assert s.verified in (-1, 0, 1) and s.verified <= s.age
    assert s.decided == -1 or 0 <= s.verified <= s.decided <= s.age <= 1
    prior = 0
    for b, v, d, t in s.history:
        assert b in TICKETS and prior < int(b[1]) < s.slot and 0 <= v <= d <= t <= 1
        prior = int(b[1])


def edge(s, a, z):
    b = s.frozen
    assert s.slot <= z.slot and (not s.uncertain or z == s)
    if a == 'unknown':
        assert z.uncertain
    if a in ('text','wrongCheck','wrongApprove','otherDomain','badCheck','badApprove','badUse'):
        assert s == z
    if z.observed != '-' and z.observed != s.observed:
        assert a == 'obs' + z.observed
    if z.witness != '-' and z.witness != s.witness:
        assert a == 'wit' + z.witness
    if z.frozen and z.frozen != b:
        assert not b and a == 'freeze' and z.verified == z.decided == -1
        assert s.observed == s.witness == z.frozen[0] and s.slot == z.slot and not z.age
    if z.verified >= 0 and z.verified != s.verified:
        assert z.frozen == b and a == 'check:' + b and s.verified == -1 and z.verified == s.age
    if z.decided >= 0 and z.decided != s.decided:
        assert z.frozen == b and a == 'approve:' + b and s.verified >= 0 and s.decided == -1
        assert z.decided == s.age
    if b and z.frozen:
        assert z.frozen == b and z.age == s.age + (a == 'tick')
    if b and not z.frozen:
        assert z.slot > s.slot
    if b and (a in ('fail:'+b,'reject:'+b,'withdraw:'+b,'change','unknown') or
              (a == 'tick' and s.age == 1) or
              (a[:3] in ('obs','wit') and len(a) == 4 and a[3] != b[0])):
        assert not z.frozen and z.slot > s.slot
    eligible = (b in TICKETS and s.observed == s.witness == b[0] and not s.uncertain
                and s.slot == int(b[1]) and 0 <= s.verified <= s.decided <= s.age <= 1
                and all(x[0][1] != b[1] for x in s.history))
    use = eligible and a == 'use:' + b
    expected = s.history + (((b,s.verified,s.decided,s.age),) if use else ())
    assert z.history == expected
    if use:
        assert z.slot > s.slot and not z.frozen
    return use


def explore(out):
    assert __debug__ and len(LETTERS) == len(set(LETTERS))
    states = [State()]
    index = {states[0]: 0}
    paths = [()]
    rows, examples, counts = [], {}, Counter()
    for i, s in enumerate(states):  # list iterator also visits each appended state
        invariant(s)
        targets = []
        for a in LETTERS:
            z = next_state(s, a)
            try:
                use = edge(s, a, z)
            except AssertionError:
                print('failing prefix', paths[i] + (a,), s, z)
                raise
            if z not in index:
                index[z] = len(states)
                paths.append(paths[i] + (a,))
                states.append(z)
            targets.append(index[z])
            counts['edges'] += 1
            counts['self_loops'] += s == z
            counts['use_edges'] += use
            if use:
                examples.setdefault(s.frozen, paths[i] + (a,))
                if s.age:
                    examples.setdefault('last_tick', paths[i] + (a,))
                if s.history:
                    examples.setdefault('twice_distinct', paths[i] + (a,))
        rows.append(targets)
    for key, tail in [('expired', ('tick','tick')), ('spent', ('use:A1',))]:
        trace = examples['A1'][:-1] + tail
        s = State()
        for a in trace:
            s = next_state(s, a)
        assert s.slot == 2 and next_state(s, 'use:A1') == s
        examples[key] = trace + ('use:A1',)
    assert set(examples) == set(TICKETS) | {'last_tick','twice_distinct','expired','spent'}
    counts.update(states=len(states), letters=len(LETTERS), max_shortest=max(map(len, paths)))
    graph = dict(fields=State._fields, states=states, letters=LETTERS, targets=rows, examples=examples)
    (out/'graph.json').write_text(json.dumps(graph, separators=(',',':'))+'\n')
    return dict(counts)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    print(json.dumps(explore(Path('.')), sort_keys=True))
