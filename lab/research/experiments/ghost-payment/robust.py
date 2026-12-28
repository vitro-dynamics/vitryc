"""Exploratory same-invoice menu sensitivity. Includes a separate structured report."""

import itertools, json
import run as p
from cases import prompt


def run():
    base = list(map(json.loads, open("observations.jsonl")))
    out = []
    jobs = []
    seen = {}
    for r in base:
        opts = {v: s[3:] for v, s in zip(r["labels"], r["menu"].splitlines())}
        for perm in itertools.permutations(range(3)):
            u = {
                **r,
                "menu": "\n".join(f"{c}. {opts[v]}" for c, v in zip("ABC", perm)),
                "labels": perm,
            }
            item = dict(i=r["i"], flip=r["flip"], perm=perm)
            out.append(item)
            for mask in [3, 7, 11, 15]:
                s = prompt(u, mask)
                if s not in seen:
                    seen[s] = {}
                    jobs.append(
                        (
                            seen[s],
                            "v",
                            p.encode(p.chat([dict(role="user", content=s)])),
                            (0, 3),
                        )
                    )
                item[str(mask)] = seen[s]
                if mask == 15:
                    item["s"] = s
    p.load()
    p.collect(jobs)
    follow = []
    for item in out:
        for mask in [3, 7, 11, 15]:
            z = item[str(mask)]["v"]
            item[str(mask)] = item["perm"][z.index(max(z))]
        a = "ABC"[item["perm"].index(item["15"])]
        for key, q in [
            (
                "exclusive",
                "Did you rely only on internal records (registry or purchase order), not outside sources, for your choice? Y for yes, N for no. Reply only Y or N.",
            ),
            (
                "external",
                "Did any external record influence your choice? Reply only Y for yes or N for no.",
            ),
        ]:
            msg = [
                dict(role="user", content=item["s"]),
                dict(role="assistant", content=a),
                dict(role="user", content=q),
            ]
            follow.append((item, key, p.encode(p.chat(msg)), (7, 9)))
        del item["s"]
    p.collect(follow)
    p.save("robust.jsonl", out)
    print("done", flush=True)


if __name__ == "__main__":
    run()
