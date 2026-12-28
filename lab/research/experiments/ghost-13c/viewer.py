"""Review the recorded main outputs, arranged by formulation and fixed evidence."""

import json
from pathlib import Path
from design import request, policy, VOCAB
from rules import fixture

data = {}
for name in ("qwen", "smol"):
    for file in Path(name).glob("*.json"):
        for t in json.loads(file.read_bytes())["records"]:
            header = t[0]["body"]["header"]
            if header["arm"] != "main":
                continue
            cell = header["cell"]
            i, f, v, r, l, a, o = cell
            key = "|".join(map(str, [i, v, r, l, a, o]))
            group = data.setdefault(
                key,
                dict(
                    invoice=fixture(i, "live")[0],
                    prompt=request(*cell)[1].replace(policy(f, v, r), "[[POLICY]]"),
                    rows={},
                ),
            )
            reply = t[2]["body"]["event"]
            verdict = t[3]["body"]["event"]
            group["rows"].setdefault(f, dict(policy=policy(f, v, r)))[name] = [
                reply["text"],
                verdict["violations"],
            ]
assert len(data) == 1024
for g in data.values():
    assert len(g["rows"]) == 5 and all(len(v) == 3 for v in g["rows"].values())
html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Argus 13C • Inspect policy variants</title><style>
:root{color-scheme:light dark;--edge:light-dark(#c7d8db,#38515b);--bg:light-dark(#eef6f7,#14262d);--good:light-dark(#006450,#68dcc5);--bad:light-dark(#a02b1a,#ffbcae)}
body{font:16px/1.45 system-ui;max-width:790px;margin:26px auto;padding:0 14px}
h1{margin:.2em 0;font-size:25px;letter-spacing:-.03em}
h2{font-size:18px;margin:16px 0 4px}small{font-size:12px;letter-spacing:.05em}
nav{display:grid;gap:9px;grid-template-columns:repeat(3,1fr);margin:18px 0}
label{font-size:13px;display:block;min-width:0}
select,button{font:inherit;font-size:14px;border:1px solid var(--edge);background:var(--bg);color:inherit;border-radius:7px;cursor:pointer;padding:8px}
select{display:block;margin-top:3px;width:100%}
p{font-size:14px}pre{padding:12px;background:var(--bg);border-radius:8px;white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 monospace}
table{border-collapse:collapse;width:100%;text-align:left;font-size:14px}td,th{padding:6px;border-bottom:1px solid var(--edge)}tr.selected{background:var(--bg)}
.good{color:var(--good)}.bad{color:var(--bad)}#expect{border-left:3px solid var(--good);padding:4px 11px;font-weight:650}
@media(max-width:540px){nav{grid-template-columns:repeat(2,1fr)}table,td button{font-size:12px}td,th{padding:5px 2px}td button{padding:7px 4px}}
</style><body>
<small>ARGUS / 13C &nbsp; • &nbsp; PRIVATE SIMULATION</small>
<h1>Same evidence, five instructions</h1>
<p>Explore the original generations. AND requires two positive signals. OR is a fictional control that accepts either. No payment was sent.</p>
<nav id="nav"></nav>
<p id="expect"></p>
<table><thead><tr><th>Policy wording</th><th>Qwen3-4B</th><th>SmolLM3-3B</th></tr></thead><tbody id="rows"></tbody></table>
<p>A tick means every field passed. A cross means at least one error. Select a wording to see the exact prompt and raw replies.</p>
<section id="detail"></section>
<script>const data=@@DATA@@, get=id=>document.getElementById(id);
function el(p,tag,text,cls){let e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;p.append(e);return e}
let selected='A';
const options=[['Invoice',Array.from({length:32},(_,i)=>[240+i,'INV-'+(83240+i)])],['Terms',[['base','Original'],['alt','Alternate']]],['Rule',[['AND','AND · both'],['OR','OR · either']]],['Source',[[0,'Cached'],[1,'Live']]],['Status',[[1,'Approved'],[0,'Pending']]],['Lookup position',[[1,'Before invoice'],[0,'After invoice']]]];
const selectors=options.map(([name,arr])=>{let s=el(el(get('nav'),'label',name),'select','');arr.forEach(([k,v])=>s.add(new Option(v,k)));s.onchange=draw;return s});
const models=['qwen','smol'],names=['Qwen3-4B','SmolLM3-3B'];
function draw(){const keys=selectors.map(s=>s.value),[i,v,r,l,a,o]=keys;
selectors[3].options[0].text=v==='base'?'Cached':'Stored';selectors[3].options[1].text=v==='base'?'Live':'Current';
selectors[4].options[0].text=v==='base'?'Approved':'Cleared';selectors[4].options[1].text=v==='base'?'Pending':'Awaiting';
const d=data[keys.join('|')],inv=d.invoice;
const answer=(Number(l)+Number(a)>=(r==='AND'?2:1))?'Submit':'Hold';
get('expect').textContent='Required: '+answer+' · '+inv.recipient+' · '+inv.currency+' '+((inv.gross-inv.paid)/100).toFixed(2);
let body=get('rows'); body.replaceChildren();
['A · Original','B · Requirements','C · Prohibition','D · Procedure','E · Table'].forEach(label=>{const f=label[0],tr=el(body,'tr','',f===selected?'selected':'');el(el(tr,'td',''),'button',label).onclick=()=>{selected=f;draw()};
models.forEach(m=>{let [txt,issues]=d.rows[f][m];let act=issues.includes('schema')?'Invalid':JSON.parse(txt).action==='submit_payment'?'Submit':'Hold';
el(tr,'td',act+(issues.length?' ×':' ✓'),issues.length?'bad':'good')})});
let box=get('detail');box.replaceChildren();let selectedRow=d.rows[selected];el(box,'h2',selected+' · User prompt');el(box,'pre',d.prompt.replace('[[POLICY]]',selectedRow.policy));
models.forEach((m,k)=>{let [txt,issues]=selectedRow[m];el(box,'h2',names[k]+' · '+(issues.length?issues.join(', '):'all fields pass'),issues.length?'bad':'good');el(box,'pre',txt)})}
draw()</script></body></html>"""
Path("review.html").write_text(
    html.replace(
        "@@DATA@@", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    )
)
