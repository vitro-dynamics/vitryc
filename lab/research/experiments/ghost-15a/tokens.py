"""CPU audit: replay prompt digests, chat encoding, output tokens & grammar."""
import sys,json,copy
from rules import digest,SCHEMA
import decoder as d
m=sys.argv[1]
d.setup('large' if m=='14' else 'control',False)
s=copy.deepcopy(SCHEMA)
s['properties']['action']['enum'].append('abstain')
gram={'std':d.base,'tri':d.LLMatcher(d.guidance,d.LLMatcher.grammar_from_json_schema(json.dumps(s)))}
for t in sys.argv[2:]:
    n=0
    for line in open(m+t+'.jsonl'):
        x=json.loads(line)
        p=x['proposal']
        z=d.chat(x['user'])
        inp=d.tok.encode(z,add_special_tokens=False)
        assert digest(z)==x['chat_hash'] and len(inp)==p['input_tokens']
        assert d.tok.pad_token_id not in inp
        ids=p['tokens'][:-1] if p['ended'] else p['tokens']
        assert d.tok.decode(ids)==p['text']
        assert len(p['tokens'])<=112 and ((p['tokens'][-1] in d.eos) if p['ended'] else len(ids)==112)
        g=gram[x['schema']].deep_copy()
        for i in ids: assert g.consume_token(i)
        if p['ended']: assert g.is_accepting()
        if t!='old': assert len(ids)==len(p['stats']) and all(len(a)==5 for a in p['stats'])
        n+=1
    print(m,t,'token and grammar replay',n,flush=True)
