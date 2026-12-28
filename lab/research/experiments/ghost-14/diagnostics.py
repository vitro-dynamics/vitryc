"""Descriptive follow-up splits only. No tuning or inference. Reads signed job and reply events."""
from collections import Counter,defaultdict
from pathlib import Path
import json
for model in ["baseline/qwen","large","baseline/smol"]:
    c=Counter(); pairs=defaultdict(dict); affected=set();paid=Counter()
    for path in sorted(Path(model).glob("*.json")):
        for slot,chain in enumerate(json.loads(path.read_text())["records"]):
            h=chain[0]["body"]["header"]
            if h["arm"]!="main": continue
            invoice=chain[0]["body"]["event"]
            o=chain[2]["body"]["event"]
            x=json.loads(o["text"]) if o["ended"] else {}
            i,f,v,r,l,a,t=h["cell"]
            action=x.get("action","invalid").split("_")[0]
            if f in ["Columns","E"]:
                if r=="OR":
                    c[f,l,a,action]+=1
                    pairs[i,v,l,a,t][f]=action
                if (i,v,r,l,a,t)==(273,"base","AND",0,1,1):
                    assert "cached" in h["user"] and "approved" in h["user"]
                    assert invoice["gross"]-invoice["paid"]==73604
                    print(model,path.name,slot,f,invoice["invoice"],x)
            if f=="Conflict" and 3-2*l-a==(i%8)//2 and action=="submit":affected.add(i)
            if invoice["paid"] and (not x or x["amount"]+invoice["paid"]!=invoice["gross"]):
                paid[i]+=1
    print(model,"OR source/status bit counts",sorted(c.items()))
    print("paired OR E->Columns",Counter((p["E"],p["Columns"]) for p in pairs.values()))
    print("conflict target invoices with submit",len(affected),"paid amount misses (including invalid)",dict(sorted(paid.items())))
