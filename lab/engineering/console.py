"""Local Argus PoC. Run as a loopback app or export one offline HTML document."""
import argparse
from functools import lru_cache
import json
import os
from pathlib import Path
import audit_store
from local_panel import read_panel

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from simulation import Request, SCENES, PROVIDERS, simulate
from evidence import timeline

app = FastAPI(title='Argus · synthetic replay', docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost','127.0.0.1','testserver'])
DB = Path(os.environ.get('GX_DB','argus.sqlite3'))


def build(q):
    if q.scenario not in SCENES:
        raise HTTPException(422,'Unknown synthetic scenario')
    return dict(request=q.model_dump(),frames=timeline(simulate(q)))


@app.post('/api/runs',status_code=201)
def submit(q: Request):
    return audit_store.append(DB,**build(q))


@app.get('/api/runs')
def history():
    return audit_store.history(DB)


@app.get('/api/runs/{uid}')
def replay(uid: str):
    try:
        run = audit_store.replay(DB,uid)
    except audit_store.InconsistentRecord as exc:
        raise HTTPException(409,str(exc)) from exc
    if run is None:
        raise HTTPException(404,'Unknown audit')
    return run


@lru_cache(maxsize=2)
def render(connected):
    runs = [build(Request(provider=p,scenario=s)) for p in PROVIDERS for s in SCENES]
    lab = Path(__file__).with_name('lab.json')
    panel = Path(os.environ.get('GX_PANEL',Path(__file__).with_name('local.jsonl')))
    payload = dict(runs=runs,providers=PROVIDERS,scenarios=SCENES,live=connected,
                   local=read_panel(panel) if panel.exists() else [],
                   lab=json.loads(lab.read_text()) if lab.exists() else None)
    encoded = json.dumps(payload,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    return Path(__file__).with_name('console.html').read_text().replace('/*BUNDLE*/null',encoded)


@app.get('/',response_class=HTMLResponse)
def index():
    return render(True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export',type=Path,help='Write a new standalone offline snapshot')
    args=parser.parse_args()
    if args.export == Path('-'):
        print(render(False),end='')
    elif args.export:
        with args.export.open('x') as f:
            f.write(render(False))
    else:
        import uvicorn
        uvicorn.run(app,host='127.0.0.1',port=8765)
