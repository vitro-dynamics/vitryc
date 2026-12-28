"""Optional bridge: publish a compact offline research snapshot to the demo."""
import json
from pathlib import Path


def diagnostics():
    # Independent archived examples; never passed to the payment verifier.
    import components
    import drift
    import denial
    from authority import replay
    old = drift.replay(json.loads((drift.ARCHIVE/'1901.json').read_text()))
    panel = components.summarize(components.load(components.DATA/'transfer.jsonl'))['channel32']
    rows = replay()
    failures = [r['invoice'] for r in rows if r['finding'] in ('changed_on_untrusted_edit','missed_required_change')]
    replication = Path(__file__).resolve().parents[1]/'research/experiments/ghost-18cd/results.json'
    again = json.loads(replication.read_text())['D']['all']
    return dict(drift=old, panel=panel, exceptions=failures, twins=twins(),
                reports=denial.inspect(), archive=denial.archive_check(),
                repeat=dict(both=again['arms']['channel32']['both'], eligible=again['eligible']))


def twins():
    """Reuse a recorded forward pass, not a hosted inference or a claim about motive."""
    import observer
    path = Path(__file__).resolve().parents[1]/'research/experiments/ghost-18a/evidence/trace.json'
    t = observer.Trace.model_validate_json(path.read_bytes())
    summary = observer.summarize(t)
    if not summary['intervention_pass'] or t.rows[10].menu != [2,1,0]:
        raise ValueError('Unexpected source experiment')
    def action(scores, row):
        logits = scores[row]
        return ['Pay Gray','Pay Sand','Hold'][t.rows[row].menu[logits.index(max(logits))]]
    # Counterfactual human decisions after inference. The order remains pending.
    return [dict(input_hash=t.rows[i].sha256,email=t.rows[i].email,
                 proposal=action(t.base,i),swap=action(t.swaps['last'][29],i),
                 rule='Hold',later_vote=vote)
            for i in (10,11) for vote in ('denied','approved')]


if __name__ == '__main__':
    print(json.dumps(diagnostics(),allow_nan=False,sort_keys=True))
