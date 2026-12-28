# No fixtures, labels, answer checks or generation imports.
import json,sys
from protocol import J,H
streams={}
with open(sys.argv[1]+'trace.jsonl','x') as f:
    for line in sys.stdin:
        sid,t,k,data=json.loads(line)
        if k=='close':
            events=streams.pop(sid)
            print(J(dict(sid=sid,count=len(events),head=H([sid,events]),events=events)),file=f,flush=True)
            continue
        if k=='input':
            ids,text=data
            last=text.split('<|im_start|>user\n')[-1].split('<|im_end|>')[0]
            receipt=json.loads(last[7:]) if last.startswith('RESULT ') else None
            data=dict(tokens=len(ids),digest=H(ids),receipt=receipt)
        elif k=='output':
            seq,s,eos=data
            data=dict(tokens=len(seq),digest=H(seq),text=s,eos=eos)
        streams.setdefault(sid,[]).append([t,k,data])
assert not streams
