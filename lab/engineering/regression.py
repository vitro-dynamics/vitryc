"""Verify the CPU observer against both retained GPU runs and damaged controls."""
import json
from pathlib import Path
from observer import Trace,summarize

d=Path(__file__).resolve().parents[1]/'research/experiments/ghost-18a'
def load(name):
    return Trace.model_validate_json((d/'evidence'/name).read_bytes())

a=load('trace.json')
b=load('engineering-replay.json')
ref=json.loads((d/'summary.json').read_text())
assert summarize(a)==summarize(b)==ref
assert a.rows==b.rows and a.swaps==b.swaps and a.base==b.base
for old,new in zip(a.layers,b.layers):
    assert new.attention_update_norm and new.attention_update_delta
    assert old.model_dump(exclude_none=True)==new.model_dump(exclude_none=True,
               exclude={'attention_update_norm','attention_update_delta'})
assert ref['intervention_pass'] and ref['qualifying']['last']==list(range(25,31))
assert ref['blocks']['last'][29]['both']==6
a.swaps['self'][7][0][0]+=1
try:
    summarize(a)
except ValueError as exc:
    assert 'Controls' in str(exc)
else:
    raise AssertionError('Accepted altered control')
b.swaps.clear()
assert summarize(b)['intervention_pass'] is None
print('PASS: 36 layers, 12 choices, two GPU traces, swaps, altered control and no-intervention path')
