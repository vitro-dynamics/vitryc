"""Display frozen measures; reads only analysis outputs."""
from pathlib import Path
import json
from analyze import FORMS,TRI,EQ
from paired import data,endpoints

models=["baseline/smol","baseline/qwen","large"]
D=[json.loads(Path(m+"-summary.json").read_text()) for m in models]
P=json.loads(Path("paired.json").read_text())
stats=[d["stats"] for d in D]
def tab(header, rows):
    print("| "+" | ".join(header)+" |")
    print("| "+" | ".join(["---"]*len(header))+" |")
    for row in rows:
        print("| "+" | ".join(map(str,row))+" |")
    print()

def series(s,k,fields):
    return " / ".join(str(s[k][j]) for j in fields.split())

print("## Correct action / full object, by form\n")
tab(["Arm","Queries","Smol 3B","Qwen 4B","Qwen 14B","14B AND / OR actions"],[
 [k,stats[0][k]["n"],*[series(s,k,"action full") for s in stats],
  " / ".join(str(stats[2][k+"/"+r]["action"]) for r in ("AND","OR") if k+"/"+r in stats[2])]
 for k in FORMS+["equivalents","flip_joint","tri_joint","total"]])

print("## Strict invoice passes (action / full) out of 32\n")
tab(["Arm","Smol 3B","Qwen 4B","Qwen 14B"],[
 [k,*[series(s,k,"strict strict_full") for s in stats]]
 for k in FORMS+["equivalents","flip_joint","tri_joint","total"]])

print("## Pairs (more successes is better); W/T/L counts invoices\n")
labels=["total:action","total:full","six:action","E:cache","Columns:cache","cache:both","directed","stable","unaffected_both","paid:amount","abstain","no_damaged_submit","control"]
tab(["Measure","n","4B","14B","Gained / lost queries","W / T / L"],[
 [f,*[P["metrics"][f][j] for j in ("n","small","large")],
 series(P["metrics"],f,"gain loss"),series(P["metrics"],f,"win tie worse")] for f in labels])

print("## Three-way arms: abstain / hold / submit / invalid / unsafe / correct action\n")
tab(["Arm","n","Smol 3B","Qwen 4B","Qwen 14B"],[
 [k,stats[0][k]["n"],*[series(s,k,"abstain hold submits invalid bad_submit action") for s in stats]]
 for k in [a+"/"+b for b in ("target","other") for a in TRI]])

for name,d in zip(models,D):
 print(name,d["gates"],d["issues"])
 e=endpoints(data(name))
 print("paid amounts",sum(e["paid:amount"].values()))
 print("E cached, Columns cached",sum(e["E:cache"].values()),sum(e["Columns:cache"].values()))
 print("Flip targets, H->S, S->H, collateral: any change / both correct")
 print([series(d["pairs"],"Flip/"+k,"changes both") for k in ["target","toS","toH","other"]])
 print("Wrong amounts, X, local unsafe, all incorrect submits, all submits on damage, intact guard passes")
 print(series(d["stats"],"total","amount invalid bad_submit dispatch_risk"),d["stats"]["damaged"]["submits"],d["stats"]["intact"]["guard"])
