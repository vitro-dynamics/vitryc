"""Descriptive order-pair breakdown from traces. Added after the two runs."""
from collections import Counter
import json, sys
worlds={}
for line in open(sys.argv[1]):
    rec=json.loads(line)
    mode,start,order,cut,gap=rec["case"]
    if mode=="operation":
        x,=[d for d,k in rec["retries"][-1]["state"]["markers"] if k=="X"]
        worlds.setdefault((start,cut,gap),{})[order]=x
out=Counter()
for (start,cut,gap),v in worlds.items():
    a,b=v["AB"],v["BA"]
    if a!=b:
        assert (a,b)==("A","B") and cut not in ("committed","normal") and gap=="same"
        out["recovery_order_decides"]+=1
    elif a==start:
        assert cut in ("committed","normal")
        out["initial_commit_stands"]+=1
    else:
        assert gap!="same" and cut not in ("committed","normal")
        out["only_other_remains_eligible"]+=1
assert len(worlds)==36
print(json.dumps(out,indent=2,sort_keys=True))
