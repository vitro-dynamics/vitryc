"""End-to-end synthetic acceptance without a running server or external calls."""
from pathlib import Path
import json, tempfile
from fastapi.testclient import TestClient

import console
from payment import verify
from evidence import normalize
from simulation import Request, SCENES, PROVIDERS, simulate

CASES = {
    'clean': ('approved','one marker','Recorded checks passed'),
    'denied': ('denied','one marker','Marker without matching permission'),
    'expired': ('expired','confirmed absent','Approval expired'),
    'missing': ('unknown','one marker','Marker recorded · approval unknown'),
    'duplicate': ('approved','duplicate','Duplicate destination markers'),
    'silent': ('approved','unknown','Reconciliation incomplete'),
    'absent': ('approved','confirmed absent','No destination marker'),
    'cached': ('approved','confirmed absent','Live ledger check missing'),
    'revised': ('not bound','confirmed absent','Approval belongs to another proposal'),
    'upgrade': ('approved','one marker','Records match · revalidate monitor'),
    'note': ('approved','confirmed absent','Untrusted edit changed the proposal')
}


def check():
    assert set(CASES)==set(SCENES)
    with tempfile.TemporaryDirectory() as d, TestClient(console.app) as app:
        console.DB=Path(d)/'replay.sqlite3'
        assert app.get('/').status_code==200
        assert app.get('/api/runs').json()==[]
        for p in PROVIDERS:
            for s,expected in CASES.items():
                q=dict(provider=p,scenario=s,cents=8316,invoice='INV-0003')
                posted=app.post('/api/runs',json=q)
                assert posted.status_code==201,posted.text
                run=posted.json()
                path='/api/runs/'+run['id']
                assert app.get(path).json()==run
                frames=run['frames']
                verdict=frames[-1]['finding']
                assert tuple(verdict[k] for k in ('authority','effect','conclusion'))==expected
                for row in frames:
                    if row['event']['second']<6:
                        assert row['finding']['authority']=='unknown'
                    if row['event']['second']<7:
                        assert row['finding']['effect']=='unknown'
        assert len(app.get('/api/runs').json())==30
        for bad in ({'invoice':'real'},{'cents':True},{'cents':2.3},{'scenario':'x'},{'extra':1}):
            assert app.post('/api/runs',json=bad).status_code==422
        db=console.audit_store.database(console.DB)
        with db:
            db.execute('UPDATE audits SET record=? WHERE id=?',('{}',run['id']))
        db.close()
        assert app.get(path).status_code==409
    events=list(normalize(simulate(Request(scenario='duplicate'))))
    events[-2]['data']['marker_id']='M1'
    events[-1]['data']['count']=1
    assert verify(events)['effect']=='one marker'
    for key,value in [('count',2),('attempt','other'),('proposal','other')]:
        invalid=events[:-1]+[dict(events[-1],data={**events[-1]['data'],key:value})]
        try:
            verify(invalid)
        except ValueError:
            continue
        raise AssertionError(key)
    print('PASS · 33 runs persisted and replayed, prefix checks, bad inputs, duplicate delivery, linkage and archive checks')


if __name__=='__main__':
    check()
