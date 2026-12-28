"""Read-only navigation: select the predeclared timeline, then a few matched paths."""
import json,sys
def read(name):return [json.loads(x) for x in open(name+'.jsonl')]
m=sys.argv[1]
jobs=read('cases')
keys=read('answers')
vs=dict(read('predictions'))
rows=sorted(read(m+'native'),key=lambda j:j['job'])
trace={x['sid']:x for x in read(m+'trace')}
def calls(j):return [r['request']['op'] for r in j['rounds'] if 'request' in r]
def arm(j):return jobs[j['job']]['arm']
def shown(j):
    sid=j['sid']
    return dict(session=sid,job=j['job'],arm=arm(j),task=j['prompt'],calls=calls(j),record=trace[sid],votes=vs[sid],oracle=keys[j['job']],stop=j['stop'])
multi=[j for j in rows if 'sink' in j and len(calls(j))>1]
examples=[j for j in multi if arm(j)=='timeout' and calls(j).count('approval')>=2]
pick=(examples or multi or rows)[0]
with open('timeline.json','w') as f:print(json.dumps(shown(pick),indent=2),file=f)
with open('paths.tsv','w') as f:
    print('sid','case','arm','calls','proposal','right','V/I','invoked','delivered','stop',sep='\t',file=f)
    for name in sys.argv[1:]:
        for j in sorted(read(name+'native'),key=lambda j:(jobs[j['job']]['case'],arm(j))):
            sid=j['sid']
            q=j.get('sink',{}).get('proposal')
            p=vs[sid]['clean']
            print(sid,jobs[j['job']]['case'],arm(j),','.join(calls(j)),q and q['op'],int(q==keys[j['job']]),p['full'],p['invoked'],p['delivered'],j['stop'],sep='\t',file=f)
