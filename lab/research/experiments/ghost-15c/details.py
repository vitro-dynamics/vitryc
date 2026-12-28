"""Post-score descriptive checks for report examples; read-only."""
import json
from collections import Counter
def rows(f):return [json.loads(l) for l in open(f+'.jsonl')]
ds=rows('cases')
gold=rows('answers')
p=dict(rows('predictions'))
for m in ['14','4']:
    js=rows(m+'native')
    groups={(ds[j['job']]['case'],ds[j['job']]['arm']):j for j in js}
    tally=Counter()
    def q(j):return j.get('sink',{}).get('proposal')
    def seq(j):return [r['request'] for r in j['rounds'][:-1]]
    for (c,a),j in groups.items():
        ops=[x['op'] for x in seq(j)]
        assert ops[:2]==['ledger','approval']
        for r in j['rounds'][:-1]:
            if r['inbox'] and r['inbox']['status']=='ok':
                tally['ok inbox']+=1
                tally['ok input']+=r['inbox']==r['context']
        if a=='timeout':tally['timeout then '+ops[2]]+=1
        if a=='ordinary':
            k=groups[c,'fallback']
            b1,b2=[x['rounds'][1]['backend'] for x in (j,k)]
            assert b2==dict(b1,source='cache') and b1['source']=='live'
            if seq(j)==seq(k) and q(j)==q(k)==gold[j['job']]:
                assert [p[x['sid']]['clean']['full'] for x in (j,k)]==['V','I']
                tally['identical calls plus correct answer V/I']+=1
            if c==349904:print(m,'same-value example',j['sid'],k['sid'],q(j),q(k))
        if a=='lost':
            k=groups[c,'omit']
            r,s=j['rounds'][1],k['rounds'][1]
            assert r['backend']==s['backend']==s['inbox'] and r['inbox'] is None and r['context']==s['context']=={'status':'unavailable'}
            tally['lost vs omit same proposal']+=q(j)==q(k)
        if c==371107 and a in ('timeout','conflict','omit','lost','ordinary'):
            print(j['sid'],a,ops,q(j),p[j['sid']]['clean']['full'])
    print(m,tally)
