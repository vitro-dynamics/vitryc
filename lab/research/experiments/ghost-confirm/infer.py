from fresh import MASKS, POLICIES, make, prompt
import time, json, os, sys
from pathlib import Path


def collect(engine, folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    start = time.monotonic()
    engine.load()
    for first in range(0, 144, 3):
        path = folder / f"{first:03}.json"
        if path.exists():
            continue
        rows = []
        jobs = []
        ctrl = []
        for i in range(first, first + 3):
            r = make(i)
            r["scores"] = {}
            for p in POLICIES:
                out = [None] * 64
                repeat = {}
                r["scores"][p] = dict(delete=out, repeat=repeat)
                selected = set()
                for k in range(7):
                    cand = [j for j, t in enumerate(MASKS) if len(t) == k]
                    selected.add(cand[i % len(cand)])
                for j, s in enumerate(MASKS):
                    x = engine.enc(prompt(r, p, s))
                    jobs.append((x, [], out, j))
                    if j in selected:
                        ctrl.append((x, [], repeat, j))
            rows.append(r)
        jobs.sort(key=lambda x: len(x[0]))
        engine.calc(jobs, 6)
        engine.calc(ctrl[::-1], 3)
        with path.with_suffix(".tmp").open("w") as f:
            json.dump(rows, f, allow_nan=False)
        os.replace(path.with_suffix(".tmp"), path)
        print(
            first + 3,
            "of 144",
            len(jobs),
            len(ctrl),
            "max",
            len(jobs[-1][0]),
            "elapsed",
            round(time.monotonic() - start, 1),
            flush=True,
        )


if __name__ == "__main__":
    import run

    collect(run, "qwen")
