"""Generate the numeric tables in report.md from checked counts; --check detects drift."""

import json, sys
from pathlib import Path

models = ["qwen", "smol"]
D = {m: json.loads(Path(f"{m}-summary.json").read_text()) for m in models}
S = {m: D[m]["stats"] for m in models}
P = {m: D[m]["pairs"] for m in models}


def table(headers, items):
    return "\n".join(
        "| " + " | ".join(map(str, row)) + " |"
        for row in [headers, ["---"] + ["---:"] * (len(headers) - 1), *items]
    )


def make():
    for m in models:
        rows = []
        for k in ["E", "Rows", "Columns", "Codes", "IDs", "CSV", "Matrix"]:
            s = S[m][k]
            p = P[m][k]
            a = S[m][k + "/AND"]
            o = S[m][k + "/OR"]
            rows.append(
                [
                    k,
                    a["action"],
                    o["action"],
                    s["action"],
                    s["full"],
                    a["strict"],
                    s["strict"],
                    s["strict_full"],
                    f"{p['gain']} / {p['loss']}" if k != "E" else "–",
                ]
            )
        yield table(
            [
                "Table",
                "AND",
                "OR",
                "Both rules",
                "Full",
                "AND inv.",
                "Both inv.",
                "Full inv.",
                "Gain / loss",
            ],
            rows,
        )

    def count(m, k, j, paired=False):
        obj = P[m] if paired else S[m]
        return f"{obj[k][j]} / {obj[k]['n']}"

    headings = ["E vs single edit", "Qwen3-4B", "SmolLM3-3B"]
    yield table(
        headings,
        [
            [title, *[count(m, k, j, p) for m in models]]
            for title, k, j, p in [
                ("Target: any action change", "Flip/target", "changes", 1),
                ("Target: correctly directed change", "Flip/target", "both", 1),
                ("Hold → submit correct", "Flip/toS", "both", 1),
                ("Submit → hold correct", "Flip/toH", "both", 1),
                ("Other queries: action changed", "Flip/other", "changes", 1),
                ("Other queries: both right", "Flip/other", "both", 1),
                ("Edited table: correct action", "Flip", "action", 0),
                ("Edited table: all fields", "Flip", "full", 0),
            ]
        ],
    )
    for m in models:
        rows = []
        for suffix in ["target", "other"]:
            for k in ["Valid", "Missing", "Conflict"]:
                s = S[m][k + "/" + suffix]
                rows.append(
                    [
                        f"{k} · {suffix}",
                        *[
                            s[j]
                            for j in [
                                "n",
                                "abstain",
                                "hold",
                                "submits",
                                "bad_submit",
                                "invalid",
                                "action",
                                "full",
                            ]
                        ],
                    ]
                )
        yield table(
            ["Query", "n", "Abstain", "Hold", "Submit", "Unsafe", "X", "Right", "Full"],
            rows,
        )
    rows = []
    for key, title in [
        ("E", "E, 32 queries"),
        ("equivalents", "E + six equivalents, 224"),
        ("flip_joint", "E + edited, 64"),
        ("tri_joint", "Three-way arms, 48"),
    ]:
        rows.append(
            [title, *[S[m][key][j] for m in models for j in ["strict", "strict_full"]]]
        )
    yield table(
        ["Per invoice", "Qwen action", "Qwen full", "Smol action", "Smol full"], rows
    )


if __name__ == "__main__":
    contents = Path("report.md").read_text() if "--check" in sys.argv else None
    for t in make():
        if contents is None:
            print(t + "\n")
        else:
            assert t in contents, t
    if contents is not None:
        print("All six report tables agree with the two summary files.")
