"""Script-free, private inspection of matched neural decision pairs."""

from html import escape


def _table(rows, site):
    def cell(pair):
        return "<td>" + " / ".join(map(escape, pair)) + "</td>"

    pairs = []
    for row in rows:
        data = row["decisions"]
        pairs.append(
            "<tr><th>"
            + escape(row["id"])
            + "</th><td>"
            + row["role"]
            + "</td><td>"
            + escape(row["expected"])
            + "</td>"
            + cell(row["pattern"])
            + cell(data["native"])
            + cell(data[site])
            + cell(data["except-" + site])
            + "</tr>"
        )
    return (
        """<div class="scroll"><table><thead><tr><th>Pair</th><th>Role</th><th>Truth</th><th>Predicted pattern</th><th>Original</th><th>Swap here</th><th>Swap elsewhere</th></tr></thead><tbody>"""
        + "".join(pairs)
        + "</tbody></table></div>"
    )


def html(study, report, *, outcome=None):
    sections = []
    for site in study["sites"]:
        finding = report["sites"][site]
        state = finding["status"]
        parts = [
            f'<section><h2>{escape(site)} <span class="{state}">{state.replace("_", " ")}</span></h2>'
        ]
        for split in ("discovery", "replication"):
            row = finding[split]
            moved, total = row["exchanged_directions"], row["planned_directions"]
            parts.append(f'''<div class="line"><b>{split.capitalize()}</b><progress value="{moved}" max="{total}"></progress><strong>{moved} / {total}</strong></div>
            <details><summary>{len(row["exchanged_pairs"])}/{row["target_pairs"]} full pairs · {len(row["baseline_not_reproduced"])} not reproduced · {len(row["failed_controls"])}/{row["control_pairs"]} controls failed · {len(row["complement_changes"])} pairs changed elsewhere</summary>
            {_table(study[split], site)}</details>''')
        sections.append("".join(parts) + "</section>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Vitryc · Decision exchange</title><style>
body{{max-width:860px;margin:auto;padding:3vw;color:#163043;background:#f4f6f8;font:16px/1.55 system-ui;overflow-wrap:anywhere}}header{{color:#235c76;letter-spacing:.12em;font-size:12px;font-weight:700}}h1{{margin:.5em 0 0;line-height:1.15}}h2{{font-size:19px;margin:0}}section{{margin:16px 0;padding:20px;background:white;border:1px solid #d9e2e8;border-radius:12px}}span{{font:600 13px system-ui;color:#87490a}}.replicated_exchange{{color:#006c66}}.line{{display:grid;grid-template-columns:100px 1fr 64px;gap:12px;align-items:center;margin-top:18px}}progress{{width:100%;accent-color:#176fa2}}summary{{cursor:pointer;color:#455a6d;font-size:14px;padding:6px 0}}.scroll{{overflow:auto}}table{{font-size:13px;border-collapse:collapse;width:100%;white-space:nowrap}}td,th{{padding:6px;text-align:left;border-bottom:1px solid #dde4eb}}small{{color:#536b7d}}@media print{{section{{break-inside:avoid}}}}</style>
<header>VITRO DYNAMICS LIMITED / VITRYC · PRIVATE LAB</header><h1>Where did the decision change?</h1>
<p>{escape(report["model"])} · {escape(report["contrast"])}</p>
{f"<strong>Result: {escape(outcome.replace('_', ' '))}</strong>" if outcome else ""}
<p>Bars count decisions that followed the donor after a swap, <b>not accuracy</b>. Each pair tests both directions. A replicated exchange requires every target to switch both ways, all controls to stay correct and the complementary swap to leave decisions unchanged.</p>
{"".join(sections)}<p>{escape(report["scope"])}</p><small>Model revision: {escape(report["revision"])} · Paired labels follow the contrast order. Expand a row to inspect cases.</small></html>"""
