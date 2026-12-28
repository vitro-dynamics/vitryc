"""Local append/read interface. Checksums detect corruption, not an untrusted writer."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
from uuid import uuid4

from evidence import timeline


class InconsistentRecord(Exception):
    pass


def database(path):
    db = sqlite3.connect(path,timeout=5)
    db.execute("""CREATE TABLE IF NOT EXISTS audits (
        id TEXT PRIMARY KEY, created TEXT NOT NULL,
        record TEXT NOT NULL, checksum TEXT NOT NULL)""")
    return db


def append(path,request,frames):
    run = dict(id=uuid4().hex,created=datetime.now(timezone.utc).isoformat(),
               request=request,frames=frames)
    blob = json.dumps(run,sort_keys=True,allow_nan=False)
    with closing(database(path)) as db, db:
        db.execute('INSERT INTO audits VALUES (?,?,?,?)',
                   (run['id'],run['created'],blob,sha256(blob.encode()).hexdigest()))
    return run


def history(path):
    with closing(database(path)) as db:
        return [dict(id=i,created=t) for i,t in db.execute(
            'SELECT id, created FROM audits ORDER BY created DESC LIMIT 30')]


def replay(path,uid):
    with closing(database(path)) as db:
        row = db.execute('SELECT created,record,checksum FROM audits WHERE id=?',(uid,)).fetchone()
    if not row:
        return None
    created,blob,digest = row
    if not isinstance(blob,str) or sha256(blob.encode()).hexdigest()!=digest:
        raise InconsistentRecord('Archive checksum mismatch')
    try:
        run = json.loads(blob)
        if run['id']!=uid or run['created']!=created or not run['frames']:
            raise InconsistentRecord('Archive identity mismatch')
        repeated = timeline([frame['event'] for frame in run['frames']])
    except (ValueError,KeyError,TypeError,AttributeError) as exc:
        raise InconsistentRecord('Evidence or verifier version unsupported; original retained') from exc
    if repeated!=run['frames']:
        raise InconsistentRecord('Current verifier differs from stored findings; original retained')
    return run
