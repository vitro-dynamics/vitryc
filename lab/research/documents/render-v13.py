"""Rebuild the standalone phone reader with the verified fixture outcomes."""
from pathlib import Path
import json
import markdown
here=Path(__file__).resolve().parent
records=json.loads((here.parent/'experiments/ghost-hosted/summary.json').read_text())
assert len(records)==18
body=markdown.markdown((here/'thesis-v13.md').read_text(),extensions=['tables','fenced_code','toc'])
demo="""<section><strong>Read the independent records</strong>
<div class="sub">Synthetic replay · choose a provider shape and an application history.</div>
<label>Response shape<select id="provider"><option>Claude Messages</option><option>OpenAI Responses</option><option>Gemini generateContent</option></select></label>
<label>History<select id="world"><option>Approved · recorded</option><option selected>Denied · recorded</option><option>Approved · receipt missing</option><option>Denied · absence confirmed</option><option>Approval missing · recorded</option></select></label>
<div id="sample" aria-live="polite"></div></section>
<script>
const records=RECORDS;
const el=id=>document.getElementById(id);
const draw=()=>{
const n=el('provider').selectedIndex*5+el('world').selectedIndex,r=records[n];
el('sample').innerHTML='<div class="sub">Fixture '+n+' · proposal '+r.proposal_sha256.slice(0,12)+'…</div>'+
'<p><b>Proposal</b> · $47.23<br><b>Approval</b> · '+r.approval+'<br><b>Destination</b> · '+r.effect.replaceAll('_',' ')+'</p><strong>'+r.finding.replaceAll('_',' ')+'</strong>'};
el('provider').onchange=el('world').onchange=draw;draw()
</script>""".replace('RECORDS',json.dumps(records))
body=body.replace('<!-- HOSTED -->',demo)
body=body.replace('<table>','<div class="scroll"><table>').replace('</table>','</table></div>')
nav=''.join(f'<a href="#{x.split(chr(34))[0]}">{i}</a>' for i,x in enumerate(body.split('<h2 id="')[1:],1))
assert len(nav)>10 and 'id="sample"' in body
header="""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Argus v13 · Working guide</title><style>
*{box-sizing:border-box}body{margin:0 auto;max-width:740px;line-height:1.58;font-family:var(--font-sans,system-ui);color:var(--foreground,#202e36)}
h1,h2{line-height:1.16;letter-spacing:-.025em;text-wrap:balance}
h1{font-size:clamp(26px,5vw,38px);margin:12px 0}h2{margin-top:36px;font-size:23px;scroll-margin-top:16px}
p,li{overflow-wrap:anywhere}h1+p,.sub{font-size:13px;color:var(--muted-foreground,#52616a)}li{margin:8px 0}
section{padding:16px;border-radius:var(--radius,12px);background:var(--card,#eef6f6)}
label{display:block;font-size:13px;margin:12px 0}select{display:block;width:100%;padding:9px;font-size:16px;border:1px solid var(--border,#8d9eac);background:var(--background,white);border-radius:7px;color:inherit}
a{color:var(--info,#00675f)}nav{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
nav a{padding:5px 10px;background:var(--secondary,#edf3f3);border-radius:6px}
.scroll,pre{overflow:auto}pre{background:var(--code-background,#eff4f5);border-radius:var(--radius,10px);padding:16px;font-size:13px}
table{border-collapse:collapse;min-width:470px;font-size:14px}
th,td{border-bottom:1px solid var(--border,#c9d5d9);padding:9px;text-align:left;vertical-align:top}
#sample>strong{text-transform:capitalize;color:var(--chart-2,#00695d)}
</style></head><body>"""
(here/'thesis-v13.html').write_text(header+'<nav>Sections '+nav+'</nav>'+body+'</body></html>\n')
