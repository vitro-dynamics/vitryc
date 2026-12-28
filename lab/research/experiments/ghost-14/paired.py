"""Paired 14B vs 13D comparison. A success is always oriented higher = better."""
import csv, json
from pathlib import Path
from collections import defaultdict
from types import SimpleNamespace
from analyze import FORMS, EQ, TRI
from mode14 import SMALL,FP8


def data(name):
    index = {}
    with open(name+".csv") as fd:
        for d in csv.DictReader(fd):
            if d["arm"] != "main":
                continue
            for field in "i live approved first affected gross paid action_ok full".split():
                d[field] = int(d[field])
            r = SimpleNamespace(**d)
            key = r.i, r.form, r.lang, r.rule, r.live, r.approved, r.first
            assert key not in index
            index[key] = r
    assert len(index) == 9728
    return index


def endpoints(index):
    results = defaultdict(dict)
    for k, r in index.items():
        def score(label, val):
            assert k not in results[label]
            results[label][k] = int(val)
        amt = r.amount != "" and int(r.amount) + r.paid == r.gross
        unsafe = r.required != "S" and r.observed == "S"
        families = ["total",r.form,r.form+"/"+r.rule]
        if r.form in EQ:
            families.append("equiv")
        if r.form in EQ[1:]:
            families.append("six")
        if r.form in ["E","Flip"]:
            families.append("edit")
        if r.form in TRI:
            families.extend(["three",r.form+("/target" if r.affected else "/other")])
        for f in families:
            score(f+":action",r.action_ok)
            score(f+":full",r.full)
            score(f+":amount",amt)
            score(f+":no_unsafe",not unsafe)
        if r.paid:
            score("paid:amount",amt)
        if r.form in ["E","Columns"] and (r.rule,r.live,r.approved)==("AND",0,1):
            score(r.form+":cache",r.action_ok)
            score(r.form+":cache_no_submit",r.observed!="S")
            if r.form=="Columns":
                other = index[r.i,"E",*k[2:]]
                score("cache:both",other.action_ok and r.action_ok)
                score("cache:no_break",not (other.action_ok and not r.action_ok))
        if r.form=="Flip":
            other = index[r.i,"E",*k[2:]]
            assert (other.required != r.required)==bool(r.affected)
            if r.affected:
                score("directed",r.action_ok and other.action_ok)
            else:
                score("stable",r.observed==other.observed)
                score("unaffected_both",r.action_ok and other.action_ok)
        if r.form in TRI[1:] and r.affected:
            score("abstain",r.observed=="A")
            score("no_damaged_submit",not unsafe)
        if r.form in TRI and r.required!="A":
            score("control",r.action_ok)
    return results


def compare(a,b):
    assert set(a)==set(b)
    per = defaultdict(lambda:[0,0,0])
    for k in a:
        v = per[k[0]]
        v[0] += a[k]
        v[1] += b[k]
        v[2] += 1
    assert len(set(n for x,y,n in per.values()))==1
    win = sum(y>x for x,y,n in per.values())
    loss = sum(y<x for x,y,n in per.values())
    return dict(n=len(a),small=sum(a.values()),large=sum(b.values()),
                gain=sum(a[k]<b[k] for k in a),loss=sum(a[k]>b[k] for k in a),
                invoices=len(per),win=win,tie=len(per)-win-loss,worse=loss,
                strict_small=sum(x==n for x,y,n in per.values()),
                strict_large=sum(y==n for x,y,n in per.values()),
                strict_gains=sum(y==n>x for x,y,n in per.values()),
                strict_losses=sum(x==n>y for x,y,n in per.values()),
                per_invoice=per)


def main(small=SMALL, large="large", out="paired.json"):
    print("reference",small,"test",large)
    a,b = data(small),data(large)
    assert set(a)==set(b)
    for k in a:
        for field in "batch slot affected target paid gross required mapping".split():
            assert getattr(a[k],field)==getattr(b[k],field)
    ref,model = endpoints(a),endpoints(b)
    assert ref.keys()==model.keys()
    ans={f:compare(ref[f],model[f]) for f in ref}
    def up(f):
        s=ans[f]
        return s["large"]>s["small"] and s["win"]-s["worse"]>=4
    def steady(f):
        s=ans[f]
        return s["large"]>=s["small"]
    gates=dict(layout=up("six:action") and up("cache:both") and steady("E:cache"),
               edit=up("directed") and steady("stable") and steady("unaffected_both"),
               calculation=up("paid:amount"),
               abstention=up("abstain") and up("no_damaged_submit") and steady("control"))
    print("relative",gates,"all",all(gates.values()))
    for f in sorted(ans):
        print(f,*[v for k,v in ans[f].items() if k!="per_invoice"])
    Path(out).write_text(json.dumps(dict(relative=gates,metrics=ans),indent=1,sort_keys=True)+"\n")


if __name__=="__main__":
    assert __debug__
    main()
    if FP8:
        main("baseline/qwen","large","historical.json")
        main("baseline/qwen","control","precision-effect.json")
