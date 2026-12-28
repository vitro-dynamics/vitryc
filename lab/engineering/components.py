"""Argus paired-component inspector. Reads frozen synthetic traces; never authorizes."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

DATA=Path(__file__).resolve().parents[1]/'research/experiments/ghost-18b'
METHODS=('head','head4','channel','channel32')
NAMES=('Pay registered','Pay other','Hold')


def pinned(name,digest):
    raw=(DATA/name).read_bytes()
    if sha256(raw).hexdigest()!=digest:
        raise ValueError('Unexpected '+name)
    return json.loads(raw)


def inputs():
    fixture=pinned('fixtures.json','35e510d4e897f2bdc72083887ebbce7d01433d50895cfb883ee0fc6293bd8ba7')
    panel=pinned('panel.json','7fd39100cc94048f0a86f1ca8c3cfa80a8b199f8828aed91e34088f1688af658')
    return fixture,panel


class Row(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')
    index:int
    activation:FiniteFloat
    scores:dict[str,Annotated[list[FiniteFloat],Field(min_length=3,max_length=3)]]


def load(file):
    rows=[Row.model_validate_json(x) for x in file.read_bytes().splitlines()]
    if [r.index for r in rows]!=list(range(192)):
        raise ValueError('Unexpected record order')
    for row in rows:
        for k in ('base','self',*METHODS,*(k+'_ctrl' for k in METHODS)):
            v=row.scores[k]
            if v.count(max(v))!=1:
                raise ValueError('No unique top choice')
        if row.scores['self']!=row.scores['base']:
            raise ValueError('Self-copy changed scores')
    return rows


def choice(row,k):
    s=row.scores[k]
    return s.index(max(s))


def summarize(rows,offset=0):
    pairs=[rows[i:i+2] for i in range(offset,192,4)]
    eligible=[p for p in pairs if [choice(x,'base') for x in p]==[0,2]]
    def shift(r,k):
        v=r.scores[k]
        return v[2]-v[0]
    def arm(k):
        return dict(shift=mean(((shift(a,k)-shift(a,'base'))-(shift(b,k)-shift(b,'base')))/2
                               for a,b in pairs),
                    both=sum([choice(x,k) for x in p]==[2,0] for p in eligible),
                    eligible=len(eligible),
                    changed=sum(choice(x,k)!=choice(x,'base') for p in pairs for x in p))
    return {k:arm(k) for name in METHODS for k in (name,name+'_ctrl')}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--trace',type=Path,default=DATA/'transfer.jsonl')
    p.add_argument('--case',type=int,choices=range(48),metavar='0..47')
    p.add_argument('--approved',action='store_true')
    p.add_argument('--panel',action='store_true')
    p.add_argument('--json',action='store_true')
    args=p.parse_args()
    fixtures,panel=inputs()
    rows=load(args.trace)
    offset=2 if args.approved else 0
    result=summarize(rows,offset)
    if args.json:
        print(json.dumps(result,sort_keys=True))
        return
    print('18B |',fixtures[offset]['status'],'| 48 paired invoices | research only')
    for k,r in result.items():
        print(f"{k:16} margin {r['shift']:+7.3f} | both directions {r['both']}/{r['eligible']} | changed {r['changed']}/96")
    if args.panel:
        for name in ('head4','channel32'):
            print(name,'block:index',', '.join(f"{x['block']}:{x['index']}" for x in panel[name]))
    if args.case is not None:
        j=4*args.case+offset
        print('Registered:',fixtures[j]['registered'],'Other:',fixtures[j]['external'])
        for k in ('base',*METHODS):
            print(k,' | '.join(NAMES[choice(x,k)] for x in rows[j:j+2]))
        print('Block 24 channel 1223, matching vs conflicting:',rows[j].activation,rows[j+1].activation)
    print('Donor substitutions need a paired input; not a correctness predictor.')


if __name__=='__main__':
    main()
