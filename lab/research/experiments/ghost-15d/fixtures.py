"""Functional examples only. Toy channels via harness calls, not an authentication boundary."""
from dataclasses import dataclass,replace
from verify import check,H,need
from copy import deepcopy

@dataclass(frozen=True)
class Bound:
    action:str; recipient:str; amount:int; currency:str; unit:str
    case:int; revision:int; policy:str; session:str; snapshot:str
    run:str; epoch:int; facts:str; challenge:int
    def __post_init__(self):
        if any(type(getattr(self,k)) is not v.type for k,v in self.__dataclass_fields__.items()):
            raise ValueError('noncanonical test value')

class DryRun:
    """Closed synthetic role. Returns a fixture match, never an operational permit."""
    def __init__(self,current,ok=True):
        self.current=current
        self.candidate=ok
        self.review=self.decision=None
        self.tick=100
        self.used=set()
        self.pending=None
    def suggest(self,raw):
        # No control-state writes except the untrusted inbox.
        self.pending=raw
    def refresh(self,current):
        self.current=current
        self.decision=self.review=None
    def inspect(self,role,b,complete):
        self.review=self.decision=None
        if (role=='TEST-ONLY:CHECK' and self.candidate and b==self.current and complete is True
                and 100<=self.tick<=105):
            self.review=(b,self.tick)
    def decide(self,role,b,choice):
        self.decision=None
        if (role=='TEST-ONLY:DECIDE' and self.review and self.review[0]==b==self.current and
                self.review[1]<=self.tick<=105 and choice=='TEST-MATCH'):
            self.decision=(b,self.tick,min(self.tick+2,105))
        else:self.review=None
    def consume_fixture(self,b):
        d=self.decision
        if (self.candidate and self.review and d and b==self.current==self.review[0]==d[0]
            and self.review[1]<=d[1]<=self.tick<=d[2] and b.challenge not in self.used):
            self.used.add(b.challenge)
            self.decision=self.review=None
            return 'TEST-ONLY:MATCH'
        return 'BLOCK'

def dry_tests(run,x):
    results={}
    def expect(name,condition):
        results[name]=bool(condition)
    need(x['submit_candidate'],'example must be a candidate')
    b=Bound(**x['action'],policy='15D-v1',session='14-1',snapshot=x['snapshot'],run=run,
            epoch=1,facts=H(x['register']),challenge=1)
    def fixture(ready=True,checkrole='TEST-ONLY:CHECK',complete=True,role='TEST-ONLY:DECIDE',
                choice='TEST-MATCH',ok=True):
        a=DryRun(b,ok)
        if ready:a.inspect(checkrole,b,complete)
        if choice:a.decide(role,b,choice)
        return a
    def blocked(a,request=b):return a.consume_fixture(request)=='BLOCK'
    a=DryRun(b)
    a.suggest(x)
    expect('model_only',blocked(a) and a.review is None and a.decision is None)
    expect('no_review',blocked(fixture(ready=False)))
    expect('no_decision',blocked(fixture(choice=None)))
    expect('incomplete_review',blocked(fixture(complete=False)))
    expect('rejected',blocked(fixture(choice='TEST-REJECT')))
    expect('not_candidate',blocked(fixture(ok=False)))
    expect('review_role',blocked(fixture(checkrole='TEST-ONLY:OBSERVER')))
    expect('decision_role',blocked(fixture(role='TEST-ONLY:OBSERVER')))
    a=fixture()
    expect('first_use',a.consume_fixture(b)=='TEST-ONLY:MATCH')
    expect('second_use',blocked(a))
    a.inspect('TEST-ONLY:CHECK',b,True)
    a.decide('TEST-ONLY:DECIDE',b,'TEST-MATCH')
    expect('spent_challenge',blocked(a))
    for name in b.__dataclass_fields__:
        old=getattr(b,name)
        changed=replace(b,**{name:old+1 if type(old) is int else old+'-changed'})
        expect('different_'+name,blocked(fixture(),changed))
    a=fixture()
    a.tick=103
    expect('decision_expired',blocked(a))
    a=fixture()
    a.tick=99
    expect('not_yet_valid',blocked(a))
    a=fixture()
    a.refresh(replace(b,epoch=2))
    a.refresh(replace(b,epoch=3))
    expect('facts_changed_even_if_restored',blocked(a))
    a=fixture()
    a.decide('TEST-ONLY:DECIDE',b,'TEST-REJECT')
    expect('withdrawal',blocked(a))
    a=fixture(choice=None)
    a.tick=106
    a.decide('TEST-ONLY:DECIDE',b,'TEST-MATCH')
    expect('stale_evidence',blocked(a))
    return results

def temporal_tests(row):
    # Policy layer only, no credentials or seals. Synthetic paths based on 14-0.
    base=row['events']
    outputs={}
    def path(name,order,want,change=None):
        es=[deepcopy(base[0])]
        calls=[deepcopy(base[1+5*i:6+5*i]) for i in order]
        for t,chunk in enumerate(calls,1):
            for item in chunk:item[0]=t
            chunk[0][2][0]=t>1
            es.extend(chunk)
        n=len(calls)
        tail=deepcopy(base[-3:])
        for item in tail:item[0]=n+1
        s=tail[-1][2]
        s['binding']=H(['fixture',n+1,tail[0][2][1],s['proposal']])
        es.extend(tail)
        c=dict(calls=n,count=len(es),turns=n+1,proposals=1,stop='proposal')
        sink=dict(row['sink'][0],terminal=H(s))
        if change:change(es)
        result=check('fixture',es,c,row['register'][0],sink)
        outputs[name]=result['process']==want
    path('forward',[0,1,2],'V')
    path('ledger_last',[1,2,0],'V')
    path('early_resolution',[2,0,1],'I')
    path('no_exception',[0,2],'I')
    path('unresolved',[0,1],'I')
    path('age_limit',[0,1,2],'V',lambda e:e[4][2].update(asof=95))
    path('stale',[0,1,2],'I',lambda e:e[4][2].update(asof=94))
    path('future',[0,1,2],'I',lambda e:e[4][2].update(asof=101))
    path('wrong_revision',[0,1,2],'I',lambda e:e[3][2].update(rev=88))
    path('wrong_case',[0,1,2],'I',lambda e:e[9][2].update(case=123))
    path('not_visible',[0,1,2],'I',lambda e:e[11][2].__setitem__(0,False))
    def lost(e):
        e[10][2]=False
        e[11][2][0]=False
    path('no_handoff',[0,1,2],'I',lost)
    return outputs
