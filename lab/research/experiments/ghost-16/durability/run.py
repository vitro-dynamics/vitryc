"""Private 16A. Linux single-thread fork with no live SQLite connection."""
import hashlib, itertools, json, os, sqlite3, sys, tempfile, traceback
from contextlib import closing
from pathlib import Path

cuts = ('before','checked','spent','marked','committed','normal')
V, P = 'test-review', 'test-assent'

def db(path):
    c = sqlite3.connect(path, isolation_level=None)
    c.execute('PRAGMA synchronous=FULL')
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA temp_store=MEMORY')
    if c.execute('PRAGMA journal_mode').fetchone() != ('delete',) or c.execute('PRAGMA synchronous').fetchone() != (2,):
        raise RuntimeError('unexpected storage settings')
    return closing(c)

def setup(path, mode, first):
    with db(path) as c:
        unique = 'UNIQUE' if mode == 'operation' else ''
        c.executescript(f'''
          BEGIN;
          CREATE TABLE clock(t INTEGER NOT NULL);
          INSERT INTO clock VALUES(3);
          CREATE TABLE ticket(d TEXT PRIMARY KEY NOT NULL,k TEXT NOT NULL,
            reviewer TEXT,vr INTEGER,assenter TEXT,ar INTEGER,deadline INTEGER,revoked INTEGER,
            UNIQUE(d,k));
          CREATE TABLE spent(d TEXT PRIMARY KEY NOT NULL REFERENCES ticket(d));
          CREATE TABLE marker(d TEXT PRIMARY KEY NOT NULL REFERENCES spent(d),
            k TEXT NOT NULL {unique}, FOREIGN KEY(d,k) REFERENCES ticket(d,k));
        ''')
        for d,k in zip('ABCDEFGH','XXYZQRST'):
            c.execute('INSERT INTO ticket VALUES (?,?,?,?,?,?,?,?)',
                      (d,k,V,1,None if d=='F' else V if d=='G' else P,
                       None if d=='F' else 0 if d=='H' else 2,
                       2 if d=='D' else 3 if d==first else 8, int(d=='E')))
        c.execute('COMMIT')

def snapshot(path):
    with db(path) as c:
        if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or c.execute('PRAGMA foreign_key_check').fetchall():
            raise RuntimeError('integrity')
        return dict(t=c.execute('SELECT t FROM clock').fetchone()[0],
                    tickets=c.execute('SELECT * FROM ticket ORDER BY d').fetchall(),
                    spent=[r[0] for r in c.execute('SELECT d FROM spent ORDER BY d')],
                    markers=c.execute('SELECT d,k FROM marker ORDER BY d').fetchall())

def worker(path,d,cut,fd):
    def checkpoint(name):
        if name == cut:
            os.write(fd,b'CUT:'+name.encode())
            os._exit(71)
    with db(path) as c:
        sql=c.execute
        checkpoint('before')
        sql('BEGIN IMMEDIATE')
        if sql('SELECT 1 FROM marker WHERE d=?',(d,)).fetchone():
            sql('ROLLBACK')
            return 'historical'
        row=sql('''SELECT k FROM ticket,clock WHERE d=? AND reviewer=? AND assenter=?
                AND reviewer<>assenter AND 0<=vr AND vr<ar AND ar<=t AND t<=deadline
                AND revoked=0''',(d,V,P)).fetchone()
        if not row:
            sql('ROLLBACK')
            return 'denied'
        checkpoint('checked')
        sql('INSERT INTO spent VALUES (?)',(d,))
        checkpoint('spent')
        if not sql('INSERT INTO marker VALUES (?,?) ON CONFLICT DO NOTHING',(d,row[0])).rowcount:
            sql('ROLLBACK')
            return 'occupied'
        checkpoint('marked')
        sql('COMMIT')
        checkpoint('committed')
        return 'added'

def attempt(path,d,cut='normal'):
    r,w=os.pipe()
    pid=os.fork()
    if pid==0:
        os.close(r)
        try:
            reply=worker(path,d,cut,w)
            os.write(w,b'ACK:'+reply.encode())
        except BaseException:
            traceback.print_exc()
            os._exit(99)
        os._exit(0)
    os.close(w)
    with os.fdopen(r,'rb') as pipe:
        tag,_,body=pipe.read().decode().partition(':')
    status=os.waitstatus_to_exitcode(os.waitpid(pid,0)[1])
    return dict(d=d,exit=status,diagnostic=body if tag=='CUT' else None,
                ack=body if tag=='ACK' else None,state=snapshot(path))

def world(mode,first,order,cut,gap):
    with tempfile.TemporaryDirectory(dir='.') as folder:
        path=Path(folder)/'local.sqlite'
        setup(path,mode,first)
        before=snapshot(path)
        initial=attempt(path,first,cut)
        with db(path) as c:
            if gap=='age':
                c.execute('UPDATE clock SET t=4')
            if gap=='revoke':
                c.execute('UPDATE ticket SET revoked=1 WHERE d=?',(first,))
        reopened=snapshot(path)
        retries=[attempt(path,d) for d in order+'CDEFGH']
        return dict(case=[mode,first,order,cut,gap],before=before,initial=initial,
                    reopened=reopened,retries=retries)

if __name__=='__main__':
    digest=hashlib.sha256(Path('protocol.md').read_bytes()).hexdigest()
    if digest!=Path('protocol.sha256').read_text().split()[0]:
        raise SystemExit('protocol mismatch')
    with open(sys.argv[1],'x') as out:
        for case in itertools.product(('decision','operation'),'AB',('AB','BA'),cuts,('same','age','revoke')):
            print(json.dumps(world(*case),separators=(',',':')),file=out,flush=True)
