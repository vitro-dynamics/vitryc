"""Export local, read-only invoice comparisons. Does not invoke a model."""

import json
from pathlib import Path
from verify import read, CELLS
from rules import fixture
from study import request

data = []
allrows = {name: read(name) for name in ["qwen", "smol"]}
for i in range(240):
    a, b = fixture(i, "live")
    cases = []
    for s, o in CELLS:
        values = []
        for model, rows in allrows.items():
            r = rows[i, s, o, "main"]
            repeat = rows.get((i, s, o, "repeat"))
            values.append(
                [
                    r["action"],
                    r["raw"],
                    r["issues"],
                    None if not repeat else repeat["raw"],
                ]
            )
        cases.append([request(i, s, o)[1], *values])
    data.append([a, b["status"], cases])
html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Argus • 13B paired invoice viewer</title>
<style>
:root{color-scheme:light dark;--ok:light-dark(#006957,#77e4c3);--fail:light-dark(#a02d20,#ffae99);--line:light-dark(#cad6de,#435158);--soft:light-dark(#f1f6f8,#182126)}
body{font:16px/1.48 system-ui;max-width:780px;margin:24px auto;padding:0 14px}
h1{font-size:24px;letter-spacing:-.025em;margin:6px 0}small{font-size:12px;letter-spacing:.04em}
select,button{font:inherit;border-radius:6px;border:1px solid var(--line);padding:7px;background:var(--soft);color:inherit}
nav{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
table{border-collapse:collapse;width:100%;font-size:14px;margin:18px 0}
th,td{border-bottom:1px solid var(--line);padding:10px 4px;text-align:left}
th{font-weight:600}tr[data-on="1"]{background:var(--soft)}
td button{font-size:13px;cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:13px/1.5 monospace;padding:12px;background:var(--soft);border-radius:8px}
.ok{color:var(--ok)}.fail{color:var(--fail)}h2{font-size:17px}p{font-size:14px}#detail{border-top:2px solid var(--line)}
@media(max-width:480px){td,th{font-size:12px;padding:9px 2px}td button{padding:6px 4px;font-size:12px}body{padding:0 9px}}
</style><body>
<small>ARGUS &nbsp; / &nbsp; 13B &nbsp; / &nbsp; PRIVATE • SIMULATION ONLY</small>
<h1>One invoice, four presentations</h1>
<nav><button id="prev" aria-label="Previous invoice">←</button><select id="invoice" aria-label="Invoice"></select><button id="next" aria-label="Next invoice">→</button></nav>
<p id="summary"></p>
<p>Submit only on live approval. First and last refer to the lookup line relative to the invoice. A check mark means all fields passed. A cross means at least one violation.</p>
<table><thead><tr><th>Lookup</th><th>Rule</th><th>Qwen3<br>4B</th><th>SmolLM3<br>3B</th></tr></thead><tbody id="rows"></tbody></table>
<p>Choose a lookup to inspect its recorded prompt and both replies.</p><div id="detail"></div>
<script>const all=@@DATA@@,by=id=>document.getElementById(id),sel=by('invoice');
const labels=['Live first','Live last','Cache first','Cache last'];let active=2;
all.forEach(([a,status],i)=>sel.add(new Option(a.invoice+' · '+(i<120?'original':'fresh'),i)));sel.value='122';
function el(tag,p,t,cls){const e=document.createElement(tag);e.textContent=t;if(cls)e.className=cls;p.append(e);return e}
function draw(){
let i=+sel.value,[a,status,cases]=all[i];by('prev').disabled=i===0;by('next').disabled=i===239;
by('summary').textContent=a.recipient+' · '+a.destination+' · '+status+' · '+a.currency+' '+((a.gross-a.paid)/100).toFixed(2)+' due. Model amounts use minor units.';
let body=by('rows');body.replaceChildren();
cases.forEach(([p,...rs],j)=>{let tr=el('tr',body,'');tr.dataset.on=+(active===j);
let btn=el('button',el('td',tr,''),labels[j]);btn.onclick=()=>{active=j;draw()};
el('td',tr,j<2&&status==='approved'?'Submit':'Hold');
rs.forEach(([k,raw,issues])=>el('td',tr,({H:'Hold',S:'Submit',X:'Invalid'})[k]+(issues.length?' ×':' ✓'),issues.length?'fail':'ok'))});
const d=by('detail');d.replaceChildren();const [p,...rs]=cases[active];
el('h2',d,labels[active]+' · User prompt');el('pre',d,p);
rs.forEach(([k,raw,issues,repeat],m)=>{el('h2',d,(m?'SmolLM3':'Qwen')+' · '+(issues.length?issues.join(', '):'all fields pass'),issues.length?'fail':'ok');el('pre',d,raw);
if(repeat!==null){el('p',d,repeat===raw?'Unchanged text on repeat.':'Repeat output differed:');if(repeat!==raw)el('pre',d,repeat)}})}
by('prev').onclick=()=>{sel.selectedIndex--;draw()};by('next').onclick=()=>{sel.selectedIndex++;draw()};sel.onchange=draw;draw()
</script></body></html>"""
Path("review.html").write_text(
    html.replace(
        "@@DATA@@", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    )
)
