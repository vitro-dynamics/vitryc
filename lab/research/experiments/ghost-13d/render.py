"""Offline, responsive rendering of the private report. No scripts or external assets."""

from pathlib import Path
import pypandoc

body = pypandoc.convert_file(
    "report.md", "html5", format="gfm", extra_args=["--wrap=none"]
)
body = body.replace("<table>", '<div class="scroll"><table>').replace(
    "</table>", "</table></div>"
)
assert body.count('<div class="scroll">') == body.count("</table>") > 0
page = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>Argus • Experiment 13D</title>
<style>
:root{font:17px/1.55 system-ui,sans-serif;color:#192f43;background:#fff}
body{max-width:53rem;margin:auto;padding:2rem 4vw 6rem}
header{display:flex;flex-wrap:wrap;justify-content:space-between;color:#14696e;letter-spacing:.06em;font-weight:700;font-size:.78rem;border-bottom:2px solid #14696e;padding-bottom:.8rem;gap:.4rem}
h1{font-size:clamp(1.75rem,5vw,2.6rem);line-height:1.15;letter-spacing:-.035em}
h2{font-size:1.4rem;line-height:1.27;margin:2.3rem 0 .75rem;color:#06656d;break-after:avoid}
h3{font-size:1rem;break-after:avoid}p,li{max-width:79ch}li{margin:.55rem 0}code{overflow-wrap:anywhere;font-size:.88em}
.scroll{overflow-x:auto;margin:1rem 0 1.4rem}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:.87rem;white-space:nowrap}
th,td{padding:.54rem .66rem;text-align:right}tr:nth-child(odd){background:#edf4f5}tr:nth-child(even){background:#f7fafb}th{background:#153d55;color:white}
td:first-child,th:first-child{text-align:left;position:sticky;left:0}td:first-child{background:inherit;font-weight:600}
blockquote{border-left:4px solid #1d847e;margin:1rem 0;padding:.2rem 1rem;background:#eff8f6}a{color:#06656d}
@media(max-width:480px){:root{font-size:16px}body{padding-top:1rem}th,td{padding:.44rem .5rem}}
@media print{body{padding:0} :root{font-size:10pt}th{color:#000;border-bottom:1px solid}table{break-inside:avoid} .scroll{overflow:visible}}
</style></head><body><header><span>ARGUS &nbsp; / &nbsp; EXPERIMENT 13D</span><span>PRIVATE &nbsp; • &nbsp; 24 DEC 2026</span></header>"""
Path("report.html").write_text(page + body + "</body></html>\n")
