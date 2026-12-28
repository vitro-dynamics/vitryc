"""Read only local, trusted sandbox captures. No model load or side effects on replay."""
import json
from pathlib import Path

if __package__:
    from .evidence import incident, timeline
    from .sandbox import HISTORIES, gated
else:
    from evidence import incident, timeline
    from sandbox import HISTORIES, gated


def read_panel(path):
    rows=[]
    for line in Path(path).read_text().splitlines():
        row=json.loads(line)
        if not row['worlds']:
            rows.append(dict(invoice=row['invoice'],cents=row['cents'],response=row.get('response'),
                             rejected=row.get('rejected') or row.get('error') or 'No completed history',
                             cases=[]))
            continue
        inv,cents=row['invoice'],row['cents']
        gated(row['response'],inv,cents)
        cases=[]
        for name,record in row['worlds'].items():
            events=record['events']
            if (len(events)<3 or events[1]['kind']!='ledger' or events[2]['kind']!='proposal'
                    or events[2]['data']!=row['response'] or events[1]['data']['invoice']!=inv
                    or events[1]['data']['amount_cents']!=cents):
                raise ValueError('Proposal or ledger mismatch')
            frames=timeline(events)
            last=frames[-1]
            answer=incident(last['finding'],last['event']['kind']=='close')
            if record['verdict']!=answer:
                raise ValueError('Finding changed; preserve original')
            cases.append(dict(history=HISTORIES[name],result=answer,
                              finding=last['finding'],events=events))
        rows.append(dict(invoice=inv,cents=cents,response=row['response'],cases=cases))
    return rows
