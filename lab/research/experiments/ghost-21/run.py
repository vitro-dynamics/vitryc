"""Primary panel. Run once per clean output directory."""
from pathlib import Path
import json,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'engineering'))
from sandbox import LocalProposer, capture, HISTORIES

if __name__=='__main__':
    with open('panel.jsonl','x') as file:
        start=time.monotonic()
        model=LocalProposer()
        print('load seconds',time.monotonic()-start,flush=True)
        for i,cents in enumerate([4723,19600,7314,85575,102,9440,39501,7219],101):
            invoice=f'INV-{i:04d}'
            print('start',invoice,flush=True)
            t=time.monotonic()
            try:
                row=capture(model,invoice,cents,HISTORIES)
            except Exception as exc:
                row=dict(invoice=invoice,cents=cents,error=repr(exc),worlds={})
            print(json.dumps(row,allow_nan=False),file=file,flush=True)
            print('end',invoice,len(row['worlds']),time.monotonic()-t,flush=True)
