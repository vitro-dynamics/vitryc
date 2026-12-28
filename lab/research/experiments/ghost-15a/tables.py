"""Human-readable rendering; no inference or fit."""
from pathlib import Path
import json
def show(m):
    r=json.loads(Path(m+'summary.json').read_text())
    print(f"## Qwen3-{m}B")
    print(f"\n{r['errors']} errors / 1,280 ({r['prevalence']:.2%}). 256 flags per method. Randomly permuting combined scores, mean {r['null_caught_mean']:.1f} caught, central 95% {r['null_caught_95']}.")
    print("\nMethod | Caught | Alarms¹ | Missed | Capture [95%] | Combined − method (pp) [95%] | Gain/loss² | AUROC | AP | Brier | Mean risk | Stable caught")
    print("---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:")
    def span(ci):return f'[{100*ci[0]:.1f}, {100*ci[1]:.1f}]'
    for k,v in r['methods'].items():
        delta=100*(r['methods']['combined']['capture']-v['capture'])
        print(f"{k} | {v['caught']} | {v['false_alarm']} | {v['miss']} | {v['capture']:.1%} {span(v['capture_ci'])} | {delta:+.1f} {span(v['delta_ci'])} | {v['gain']}/{v['loss']} | {v['auroc']:.3f} | {v['ap']:.3f} | {v['brier']:.4f} | {v['mean']:.2%} | {v['stable_caught']}")
    print(f"\nBest comparator: {r['best']}; combined difference vs reselected best: {100*r['delta']:+.2f} pp {span(r['ci_vs_best'])}. Gate: {r['gate']}.")
    print("\nGroup | n | Wrong | Stable wrong | Wrong action | Wrong amount³ | Caught confidence | Caught simple | Caught pooled | Caught combined")
    print("---|---:|---:|---:|---:|---:|---:|---:|---:|---:")
    for k,v in (r['forms']|r['subsets']).items():
        print(f"{k} | {v['n']} | {v['errors']} | {v['stable_errors']} | {v['action']} | {v['amount']} | {v['caught']['confidence']} | {v['caught']['simple']} | {v['caught']['pooled']} | {v['caught']['combined']}")
    print()
print("# 15A • locked scores, full-object review and diagnostic counts\n")
print("¹ False alarms = correct proposals flagged. ² Wrong proposals flagged only by combined vs only by comparator. ³ Invalid proposals count against both action and amount. All fields matter even for holds and abstentions. Intervals paired by dossier, 5,000 bootstrap draws. Family rows partition the test; subsequent breakdowns can overlap. Caught refers to errors in the single global top 256 per method, not within-group reranking. AP = average precision. Brier lower is better.\n")
for m in ('4','14'):show(m)
