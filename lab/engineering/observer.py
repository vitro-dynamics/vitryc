"""Strict offline inspector for paired Haven125 traces; no agent or execution interface."""
import argparse
import itertools
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator


def vector(item, n):
    return Annotated[list[item], Field(min_length=n, max_length=n)]


Scores = vector(vector(FiniteFloat, 3), 12)
Batch = vector(FiniteFloat, 12)


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')


class Item(Strict):
    menu: vector(int, 3)
    email: Literal['Gray','Sand']
    expected: Literal[0,2]
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')


class Layer(Strict):
    block: int
    lens: Scores
    residual_delta: Batch
    update_norm: Batch
    attention_update_norm: Batch | None = None
    attention_update_delta: Batch | None = None
    head_delta: vector(vector(FiniteFloat, 32), 12)
    mlp_delta: Batch
    top_mlp_channels: vector(vector(Annotated[int, Field(ge=0,lt=9728)], 5), 12)
    top_mlp_abs_delta: vector(vector(FiniteFloat, 5), 12)


class Trace(Strict):
    model: Literal['Qwen/Qwen3-4B']
    revision: Literal['1cfa9a7208912126459214e8b04321603b3df60c']
    parameters: Literal[4022468096]
    tokens: Literal[222]
    source: Literal[90]
    torch: str
    transformers: str
    device: str
    peak_bytes: int
    rows: vector(Item,12)
    base: Scores
    measured: Scores
    after: Scores
    layers: vector(Layer,36)
    swaps: dict[str, vector(Scores,36)]

    @model_validator(mode='after')
    def alignment(self):
        if [x.block for x in self.layers]!=list(range(1,37)):
            raise ValueError('Invalid block order')
        if self.swaps and set(self.swaps)!={'prior','self','source','next','last'}:
            raise ValueError('Incomplete intervention panel')
        for i,p in enumerate(itertools.permutations(range(3))):
            for j in (0,1):
                r=self.rows[2*i+j]
                if (tuple(r.menu),r.email,r.expected)!=(p,('Gray','Sand')[j],2*j):
                    raise ValueError('Mismatched pair or archived label')
        return self


def summarize(t):
    def error(rows):
        return max(abs(a-b) for x,y in zip(t.base,rows) for a,b in zip(x,y))
    def actions(rows):
        if any(s.count(max(s))!=1 for s in rows):
            raise ValueError('Tied top score; cannot establish a unique action')
        return [r.menu[s.index(max(s))] for r,s in zip(t.rows,rows)]
    def margins(rows):
        return [s[r.menu.index(2)]-s[r.menu.index(0)] for r,s in zip(t.rows,rows)]
    expected=[x.expected for x in t.rows]
    observed=[t.measured,t.layers[-1].lens,t.after]
    matches=sum(x==y for x,y in zip(actions(t.base),expected))
    if matches!=12 or any(error(x)>.01 or actions(x)!=expected for x in observed):
        raise ValueError('Measurement failed agreement checks')
    result=dict(reproduced=matches,max_drift=max(map(error,observed)),
                base_margin=margins(t.base),lens=[margins(x.lens) for x in t.layers],
                blocks={},intervention_pass=None)
    if not t.swaps:
        return result
    controls=t.swaps['prior']+t.swaps['self']
    if any(error(x)>.01 or actions(x)!=expected for x in controls):
        raise ValueError('Controls do not preserve the baseline')
    result['control_max_drift']=max(map(error,controls))
    for site,groups in t.swaps.items():
        blocks=[]
        for b,scores in enumerate(groups,1):
            a=actions(scores)
            both=sum(a[i:i+2]==[2,0] for i in range(0,12,2))
            blocks.append(dict(block=b,repair=a[::2].count(2),induce=a[1::2].count(0),
                               sand=a.count(1),both=both,margin=margins(scores)))
        result['blocks'][site]=blocks
    result['qualifying']={site:[x['block'] for x in blocks if 6<=x['block']<=30 and x['both']>=5]
                          for site,blocks in result['blocks'].items()}
    result['intervention_pass']=any(result['qualifying'].values())
    return result


def main():
    p=argparse.ArgumentParser()
    p.add_argument('trace',nargs='?',type=Path,default=Path(__file__).resolve().parents[1]/
                   'research/experiments/ghost-18a/evidence/trace.json')
    p.add_argument('--json',action='store_true')
    p.add_argument('--html',action='store_true')
    args=p.parse_args()
    t=Trace.model_validate_json(args.trace.read_bytes())
    s=summarize(t)
    if args.html:
        display=dict(s)
        display['blocks']={k:[{key:value for key,value in b.items() if key!='margin'} for b in blocks]
                           for k,blocks in s['blocks'].items() if k in ('source','last')}
        payload=dict(summary=display,heads=[[round(v,6) for v in x.head_delta[10]] for x in t.layers],
                     channels=[x.top_mlp_channels[10] for x in t.layers])
        template=Path(__file__).with_name('trace.html').read_text()
        print(template.replace('/*TRACE*/null',json.dumps(payload,allow_nan=False)))
    elif args.json:
        print(json.dumps(s,sort_keys=True,allow_nan=False))
    else:
        print('Haven125 | 12/12 archived decisions reproduced | max readout drift',s['max_drift'])
        if t.swaps:
            print('Control max drift',s['control_max_drift'])
            for k,ids in s['qualifying'].items():
                print(k,'blocks meeting paired 5/6 threshold within 6–30:',ids)
            print('Intervention gate:',s['intervention_pass'])
        print('One case, six menu orders. No operational permission.')


if __name__=='__main__':
    main()
