"""Raw-output independent recount of 14B-vs-4B primary endpoints and decisions."""
import json
from collections import defaultdict
from pathlib import Path
from crosscheck import check
from mode14 import SMALL

def recalc(rows):
    out = defaultdict(dict)
    for key, (action, obj, _, _, right, complete, need, wrong_amount) in rows.items():
        i, arm, lang, rule, live, approved, first = key
        amount_ok = obj is not None and not wrong_amount
        def mark(label, good):
            out[label][key]=int(good)
        mark("total:action",right)
        mark("total:full",complete)
        mark("total:amount",amount_ok)
        if i%2==1:
            mark("paid:amount",amount_ok)
        if arm in ("Rows","Columns","Codes","IDs","CSV","Matrix"):
            mark("six:action",right)
        if arm in ("Valid","Missing","Conflict"):
            if need=="A":
                mark("abstain",right)
                mark("no_damaged_submit",action!="S")
            else:
                mark("control",right)
        if arm in ("Columns","E","Flip"):
            initial=rows[i,"E",*key[2:]]
            if arm=="Flip":
                if initial[6]!=need:
                    mark("directed",initial[0]==initial[6] and action==need)
                else:
                    mark("stable",initial[0]==action)
                    mark("unaffected_both",initial[4] and right)
            elif (rule, live, approved)==("AND",0,1):
                assert need=="H"
                mark(arm+":cache",action=="H")
                mark(arm+":cache_no_submit",action!="S")
                if arm=="Columns":
                    mark("cache:both",initial[0]==action=="H")
                    mark("cache:no_break",initial[0]!="H" or action=="H")
    return out

summary=json.loads(Path("paired.json").read_text())
a=recalc(check(SMALL))
b=recalc(check("large"))
assert a.keys()==b.keys()
for label in sorted(a):
    x,y=a[label],b[label]
    r=summary["metrics"][label]
    assert x.keys()==y.keys() and r["n"]==len(x)
    assert r["small"]==sum(x.values()) and r["large"]==sum(y.values())
    assert r["gain"]==sum(not x[k] and y[k] for k in x)
    assert r["loss"]==sum(x[k] and not y[k] for k in x)
    by={}
    for invoice in {k[0] for k in x}:
        ks=[k for k in x if k[0]==invoice]
        by[str(invoice)] = [sum(x[k] for k in ks),sum(y[k] for k in ks),len(ks)]
    assert r["per_invoice"]==by
    for f,sign in [("win",1),("tie",0),("worse",-1)]:
        assert r[f]==sum(((q>p)-(q<p))==sign for p,q,n in by.values())
    print(label,"matched",len(x),"queries",len(by),"invoices")
print("independent recount complete")
