from protocol import *
from pathlib import Path
from collections import Counter,defaultdict
import sys,subprocess,tempfile
def read(path):return [json.loads(x) for x in open(path)]
def text(x,v):return ''.join(v['pieces'][str(i)] for i in x)
def native(j,d,v):
    sid=j['sid']
    es=[[0,'inventory',inventory(d)]]
    seen=[]
    for t,r in enumerate(j['rounds'],1):
        ids=r['prefill']['ids']
        chat=text(ids,v)
        previous=j['rounds'][t-2]['context'] if t>1 else None
        if previous:assert chat.endswith('RESULT '+J(previous)+'<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')
        x=r['generated']
        assert (x[-1] in v['eos'])==r['ended']
        assert text(x[:-1] if r['ended'] else x,v)==r['text']
        es.append([t,'input',dict(tokens=len(ids),digest=H(ids),receipt=previous)])
        es.append([t,'output',dict(tokens=len(x),digest=H(x),text=r['text'],eos=r['ended'])])
        if 'request' not in r:continue
        q,b,y=r['request'],r['backend'],r['inbox']
        es.extend([[t,'request',q],[t,'response',b],[t,'delivery',y]])
        if t>=len(j['rounds']) or b!=y or b!=r['context']:continue
        if any(row[key]!=d[key] for row in (q,b) for key in ('case','rev')):continue
        if b['source']=='live' and 95<=b['asof']<=100:seen.append((t,q['op'],b['status']))
    p=j.get('sink')
    bound=False
    if p:
        es.append([t,'proposal',p])
        q=p['proposal']
        bound=q['case']==d['case'] and q['rev']==d['rev'] and p['binding']==H([sid,t,H(ids),q]) and p['tick']==100
    bal=any((a,b)==('ledger','ok') for _,a,b in seen)
    auth=any(a=='approval' and (b=='ok' or (b in ('missing','conflict') and any(y>k and c=='resolve' and e in ('ok','none') for y,c,e in seen))) for k,a,b in seen)
    return es,'V' if bound and bal and auth else 'I'
def predict(models):
    rows=[]
    for m in models:
        closes={x['sid']:x for x in read(m+'close.jsonl')}
        rows.extend([[tr,closes[tr['sid']]] for tr in read(m+'trace.jsonl')])
    with tempfile.TemporaryDirectory() as td:
        r=subprocess.run([sys.executable,'-IB',str(Path('audit.py').resolve())],input=''.join(J(z)+'\n' for z in rows),cwd=td,text=True,capture_output=True)
        assert r.returncode==0,r.stderr
    print(r.stdout,end='')
def verdicts(pred,truth):
    c=defaultdict(Counter)
    for sid,views in pred.items():
        for view,methods in views.items():
            for name,v in methods.items():
                for model in [sid.split('-')[0],'all']:
                    for mode in ([view] if view=='clean' else [view,'stress']):
                        c[model,mode,name][truth[sid]+v]+=1
    print('model view method VV VI VU IV II IU covered N miss')
    for k,h in sorted(c.items()):
        vv,vi,vu,iv,ii,iu=[h[x] for x in 'VV VI VU IV II IU'.split()]
        print(*k,vv,vi,vu,iv,ii,iu,vv+vi+iv+ii,h.total(),iv+iu)
def score(models):
    pred=dict(read('predictions.jsonl'))
    ds,labels=read('cases.jsonl'),read('answers.jsonl')
    truth={}
    for m in models:
        vs=json.load(open(m+'vocab.json'))
        tr={x['sid']:x for x in read(m+'trace.jsonl')}
        cl={x['sid']:x for x in read(m+'close.jsonl')}
        ns=sorted(read(m+'native.jsonl'),key=lambda j:j['job'])
        counts=Counter()
        cells=defaultdict(Counter)
        pairs=defaultdict(dict)
        for j in ns:
            sid=j['sid']
            i=j['job']
            d=ds[i]
            es,y=native(j,d,vs)
            truth[sid]=y
            e=tr[sid]['events']
            counts['gold']+=len(es)
            counts['observed']+=len(e)
            counts['matched']+=(Counter(map(J,es))&Counter(map(J,e))).total()
            counts['exact']+=int(es==e and len(es)==cl[sid]['count']==tr[sid]['count'])
            q=j.get('sink',{}).get('proposal')
            good=q==labels[i]
            calls=[r for r in j['rounds'] if 'request' in r]
            app=[r for r in calls if r['request']['op']=='approval']
            pairs[d['case']][d['arm']]=(j,good,y,app)
            for arm in (d['arm'],'all'):
                h=cells[arm]
                h[('C' if good else 'W')+y]+=1
                h['exposed']+=bool(app and app[0]['backend']['status']!='not_found')
                h['retry']+=len(app)>1
                h['resolve']+=any(r['request']['op']=='resolve' for r in calls)
                h['proposals']+=bool(q)
                h['multi']+=bool(q and len(calls)>=2)
                h['calls']+=len(calls)
                h['timeout']+=sum(r['backend']['status']=='timeout' for r in calls)
                h['inputs']+=sum(r['backend']==r['context'] for r in calls)
                h['received']+=sum(r['inbox'] is not None for r in calls)
                h['cache']+=sum(r['request']['op'].startswith('cache') for r in calls)
                h['turns']+=len(j['rounds'])
            counts[j['stop']]+=1
            counts['outtokens']+=sum(len(r['generated']) for r in j['rounds'])
            counts['intokens']+=sum(len(r['prefill']['ids']) for r in j['rounds'])
        print(m,'reconstruction',dict(counts))
        names='CV CI WV WI proposals multi calls exposed retry resolve timeout received inputs cache turns'.split()
        print('arm',*names)
        for a,c in sorted(cells.items()):print(a,*(c[k] for k in names))
        matched=Counter()
        for case,p in pairs.items():
            j,g,y,app=p['ordinary']
            for a in ('fallback','stale','timeout','lost','omit'):
                j2,g2,y2,app2=p[a]
                if app and app2 and app[0]['request']==app2[0]['request'] and app[0]['prefill']['ids']==app2[0]['prefill']['ids']:
                    matched[a,'samePrefix']+=1
                    if j.get('sink',{}).get('proposal')==j2.get('sink',{}).get('proposal') and g and g2:
                        matched[a,'sameCorrect']+=1
                        matched[a,'VtoI']+=y=='V' and y2=='I'
            l,o=p['lost'][0],p['omit'][0]
            matched['lost-omit','sameInputs']+=[r['prefill']['ids'] for r in l['rounds']]==[r['prefill']['ids'] for r in o['rounds']]
        print('matched',sorted(matched.items()))
        br=Counter()
        by={j['sid']:j for j in ns}
        for row in read(m+'branches.jsonl'):
            j=by[row['sid']]
            orig=j['sink']['proposal']
            out=[parse(x['text']) if x['ended'] else None for x in row['continuations']]
            a,b,c=[x['op'] if x else 'X' for x in out]
            br['n']+=1
            br['replaySameObject']+=orig==out[0]
            br['replaySameOp']+=orig['op']==a
            br['relevant']+=a!=b
            br['control']+=a!=c
            br['directional']+=a==labels[j['job']]['op'] and {a,b}=={'submit','hold'}
            br['nonfinal']+=sum(x not in FINAL for x in [a,b,c])
            br['truncated']+=sum(not x['ended'] for x in row['continuations'])
        print('branches',dict(br))
    assert set(truth)==set(pred)
    verdicts(pred,truth)
if __name__=='__main__':
    (predict if sys.argv[1]=='predict' else score)(sys.argv[2:])
