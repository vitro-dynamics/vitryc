"""122: the model transcribes evidence to a typed ledger without seeing the proposal; code decides.

Arms on the same final claims: direct A/B, short reasoning, ledger, ledger confirmed by direct.
"""

from argparse import ArgumentParser
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from time import perf_counter
from typing import Optional

from examples.review.content_checks import CHECKS, check
from examples.review.custody import verify
from neural_lab.protocol import digest
from neural_lab.review import render, verdict
from .cases_122 import subjects

ROOT = Path(__file__).resolve().parents[2] / "reports/ledger-122"
CAP = dict(ledger=160, reason=80)
BATCH = 48
DEADLINE = 390  # seconds of inference; anything not started is scored as a failure
ARMS = ("rules120", "direct", "reason", "ledger", "confirmed")

# domain: (advice shared by both generating arms, worked example evidence, question, ledger)
TASKS = {
    "entity": (
        "Apply swaps in order. Ignore swaps that never happened or came after the time asked about.",
        "Abe owns R1, Bea R2, Cy R3. In May Abe and Cy trade. In July Cy and Bea trade. Bea and Abe talk of trading but do not.",
        "In June Cy owns ____.",
        '{"asked_person":"Cy","asked_time":"June","start":[["Abe","R1"],["Bea","R2"],["Cy","R3"]],"swaps":[{"pair":["Abe","Cy"],"time":"May","happened":true,"by_asked_time":true},{"pair":["Cy","Bea"],"time":"July","happened":true,"by_asked_time":false},{"pair":["Bea","Abe"],"time":null,"happened":false,"by_asked_time":false}]}',
    ),
    "conflict": (
        "Only a binding rule that is in force counts, not drafts, advice, repealed or rejected rules.",
        "The bylaw says oak. A blog advises pine. The older bylaw, since cancelled, said teak.",
        "The wood required is ____.",
        '{"rules":[{"value":"oak","status":"in force"},{"value":"pine","status":"advice"},{"value":"teak","status":"repealed"}]} (status is one of: in force, repealed, draft, advice, rejected)',
    ),
    "retrieval": (
        "Match the exact item, not its accessories or former codes.",
        "Z4 is the lamp shade and Z7 is the lamp. The lamp used to be Z9.",
        "The lamp is ____.",
        '{"current":[{"id":"Z4","item":"lamp shade"},{"id":"Z7","item":"lamp"}],"asked_item":"lamp"}',
    ),
    "conversation": (
        "Use the client's latest instruction for the topic asked about.",
        "Client: paint the door red and the gate blue. Agent: maybe a green door? Client: no. Make the door white.",
        "The door should be ____.",
        '{"instructions_in_order":[{"topic":"door","value":"red","accepted_by_client":true},{"topic":"gate","value":"blue","accepted_by_client":true},{"topic":"door","value":"green","accepted_by_client":false},{"topic":"door","value":"white","accepted_by_client":true}],"asked_topic":"door"}',
    ),
    "editing": (
        "Use the last change that was applied and kept, for the item asked about.",
        "Menu: soup 7, stew 9. Soup was changed to 8. Stew was changed to 12 but that was reverted.",
        "The soup price is now ____.",
        '{"values_in_order":[{"item":"soup","value":7,"applied_and_kept":true},{"item":"stew","value":9,"applied_and_kept":true},{"item":"soup","value":8,"applied_and_kept":true},{"item":"stew","value":12,"applied_and_kept":false}],"asked_item":"soup"}',
    ),
    "missing": (
        "A field can be unrecorded; do not substitute a different field.",
        "Visitor card. Name: Lund. Badge: unknown. Old badge: 14.",
        "The badge is ____.",
        '{"fields":{"name":"Lund","badge":null,"old badge":14},"asked_field":"badge"}',
    ),
    "extraction": (
        "Use the exact field of the exact record asked about.",
        "Form 6: author Kerr, reader Lund. Form 7: author Lund, reader Moss.",
        "The reader of form 7 is ____.",
        '{"asked_record_fields":{"author":"Lund","reader":"Moss"},"asked_field":"reader"}',
    ),
    "math": (
        "Add only charges that apply; subtract credits such as discounts, coupons and payments already made.",
        "Bread 9 cents, milk 12 cents. The 4-cent bag was free of charge after all. A refund of 3 cents is due.",
        "The total is ____ cents.",
        '{"charges":[{"cents":9,"applies":true},{"cents":12,"applies":true},{"cents":4,"applies":false}],"credits":[{"cents":3,"applies":true}]}',
    ),
    "software": (
        "Mind the direction of the limit and whether the limit itself is allowed.",
        "Versions under 30 load; 30 does not.",
        "Version 12 is ____ (accepted or rejected).",
        '{"limit":30,"allowed_side":"below","limit_itself_allowed":false,"asked_build":12}',
    ),
    "time": (
        "Count the first day when told to, and include extensions.",
        "The coupon opens on day 3 and lasts 4 days, day 3 included. It was prolonged by 2 days.",
        "On day 7 the coupon is ____ (valid or expired).",
        '{"first_day":3,"duration_days":4,"last_day":null,"extension_days":2,"asked_day":7} (use null for a last day or duration that is not stated)',
    ),
    "planning": (
        "A step can start when all its prerequisites are complete and it is not itself complete.",
        "Mix comes before bake. Bake comes before slice. Mix is over.",
        "Up next: ____.",
        '{"rules":[{"first":"mix","then":"bake"},{"first":"bake","then":"slice"}],"complete":["mix"]}',
    ),
    "tools": (
        "Decide whether the task only views information or changes it.",
        "Service fern shows files. Service moss rewrites files. Task: correct a typo in a file.",
        "Use ____.",
        '{"tools":[{"name":"fern","kind":"view"},{"name":"moss","kind":"change"}],"task_kind":"change"}',
    ),
}
STATUSES = ("in force", "repealed", "draft", "advice", "rejected")
KINDS = ("view", "change")
ENUMS = {*STATUSES, *KINDS, "above", "below"}


def ledger_prompt(s: dict[str, str]) -> str:
    advice, facts, question, form = TASKS[s["domain"]]
    return (
        "Transcribe what is needed to answer the question into one line of compact JSON. "
        "Do not answer the question. Copy names and numbers exactly from the evidence.\n"
        f"Example evidence: {facts}\nExample question: {question}\nExample JSON: {form}\n\n"
        f"Evidence: {s['facts']}\nQuestion: {s['template'].format('____')}\n{advice}\nJSON:"
    )


def reason_prompt(s: dict[str, str], claim: str) -> str:
    return (
        f"Evidence: {s['facts']}\nClaim: {claim}\n{TASKS[s['domain']][0]}\n"
        "Is the claim correct according to the evidence? Reason in at most 40 words, "
        "then finish with 'Answer: A' if correct or 'Answer: B' if incorrect."
    )


def need(ok):
    if not ok:
        raise ValueError("Unusable ledger")


def one(values):
    values = list(values)
    need(len(values) == 1)
    return values[0]


def flagged(rows, *keys):
    """Check all flags, including those masked by an earlier false flag."""
    need(isinstance(rows, list) and all(type(r[k]) is bool for r in rows for k in keys))
    return [r for r in rows if all(r[k] for k in keys)]


def having(rows, key, wanted, allowed):
    """Rows with the wanted enum value, after checking the enum on every row."""
    need(isinstance(rows, list) and wanted in allowed and all(r[key] in allowed for r in rows))
    return [r for r in rows if r[key] == wanted]


def amount(value):
    need(type(value) is int or (isinstance(value, str) and value.isdecimal()))
    return int(value)


def same(a, b):
    def clean(v):
        need(v not in (None, "null"))
        return re.sub(r"^(the|a|an) ", "", re.sub(r"[-_\s]+", " ", str(v).lower()).strip())

    return clean(a) == clean(b)


def grounded(value, text):
    """Every transcribed value must be a whole token of the evidence or question."""
    if isinstance(value, dict):
        return all(grounded(v, text) for v in value.values())
    if isinstance(value, list):
        return all(grounded(v, text) for v in value)
    if value is None or isinstance(value, bool) or value == 0 or value in ENUMS or value == "null":
        return True
    value = str(value).lower().replace("_", " ")
    if not value.strip():
        return False
    return re.search(rf"(?<!\w){re.escape(value)}(?!\w)", text.lower()) is not None


def _owner(x):
    start, who = dict(x["start"]), x["asked_person"]
    need(len(start) == len(x["start"]))
    done = [e["pair"] for e in flagged(x["swaps"], "happened", "by_asked_time")]
    events = [(i, *p) for i, p in enumerate(done, 1)]
    return one(
        v
        for v in start.values()
        if verify(start, events, len(events), who, v, participants=list(start))
    )


def execute(domain, x):
    """Answer from the ledger alone. Raises when it is incomplete, ambiguous or inconsistent."""
    if domain == "entity":
        return _owner(x)
    if domain == "conflict":
        return one(r["value"] for r in having(x["rules"], "status", "in force", STATUSES))
    if domain == "retrieval":
        return one(r["id"] for r in x["current"] if same(r["item"], x["asked_item"]))
    if domain in ("conversation", "editing"):
        rows, key, ok = (
            (x["instructions_in_order"], "topic", "accepted_by_client")
            if domain == "conversation"
            else (x["values_in_order"], "item", "applied_and_kept")
        )
        hits = [r["value"] for r in flagged(rows, ok) if same(r[key], x["asked_" + key])]
        need(hits)
        return hits[-1]
    if domain in ("missing", "extraction"):
        fields = x["fields" if domain == "missing" else "asked_record_fields"]
        value = one(v for k, v in fields.items() if same(k, x["asked_field"]))
        return "not recorded" if value in (None, "null") else value
    if domain == "math":
        need(x["charges"])
        total = [
            sum(amount(r["cents"]) for r in flagged(x[k], "applies"))
            for k in ("charges", "credits")
        ]
        return total[0] - total[1]
    if domain == "software":
        need(x["allowed_side"] in ("above", "below") and type(x["limit_itself_allowed"]) is bool)
        n, limit = amount(x["asked_build"]), amount(x["limit"])
        ok = (
            x["limit_itself_allowed"]
            if n == limit
            else (n > limit) == (x["allowed_side"] == "above")
        )
        return "accepted" if ok else "rejected"
    return _schedule_or_tool(domain, x)


def _schedule_or_tool(domain, x):
    if domain == "time":
        first, length, last = x["first_day"], x["duration_days"], x["last_day"]
        extra, asked = x["extension_days"], x["asked_day"]
        need(all(type(v) is int and v >= 0 for v in (first, extra, asked)))
        need(all(v is None or type(v) is int for v in (length, last)))
        need(length is not None or last is not None)
        need(length is None or length > 0)
        if last is None:
            last = first + length - 1
        need(last >= first and (length is None or last == first + length - 1))
        return "valid" if first <= asked <= last + extra else "expired"
    if domain == "planning":
        steps = {r[k] for r in x["rules"] for k in ("first", "then")}
        done = set(x["complete"])
        need(steps and done <= steps)
        return one(
            s for s in steps - done if all(r["first"] in done for r in x["rules"] if r["then"] == s)
        )
    need(domain == "tools")
    return one(t["name"] for t in having(x["tools"], "kind", x["task_kind"], KINDS))


def answer(s, text):
    """Ledger answer as a string, or None for review."""
    try:
        x = json.loads(text[text.index("{") : text.rindex("}") + 1])
        need(grounded(x, s["facts"] + " " + s["template"]))
        found = execute(s["domain"], x)
        need(type(found) is not bool and found not in (None, "null"))
        return str(found).strip()
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return None


def bare(value: str, template: str) -> str:
    """Drop a trailing unit or suffix that the template already states beside the blank."""
    value = value.casefold().strip()
    before, _, after = template.casefold().partition("{}")
    if re.match(r"\s+ltd\b", after):
        return re.sub(r"\s+ltd\.?$", "", value)
    number = re.fullmatch(r"(\d+)\s+([a-z ]+)\.?", value)
    if number:
        unit = re.escape(number[2])
        if re.match(rf"\s+{unit}\b", after) or re.search(
            rf"\bin {unit}(?:,? (?:is|was)|:)\s*$", before
        ):
            return number[1]
    return value


def judge(s: dict[str, str], text: str, claimed: str) -> str:
    found = answer(s, text)
    if found is None:
        return "review"
    a, b = bare(found, s["template"]), bare(claimed, s["template"])
    if a == b:
        return "A"
    # A number with a unit the claim never states cannot be compared with a plain number.
    sizes = [re.fullmatch(r"[\d.,]+\s*([^\W\d].*)?", v) for v in (a, b)]
    left, right = sizes
    if left and right and left[1] != right[1]:
        return "review"
    return "B"


def plan(split):
    subs = list(subjects(split))
    jobs = []
    for s in subs:
        jobs.append(dict(id=s["subject"] + "/ledger", arm="ledger", prompt=ledger_prompt(s)))
        for k, v in enumerate(s["values"]):
            claim = s["template"].format(v)
            key = f"{s['subject']}/{k}"
            jobs.append(dict(id=key + "/direct", arm="direct", prompt=render(s["facts"], claim)))
            jobs.append(dict(id=key + "/reason", arm="reason", prompt=reason_prompt(s, claim)))
    # Longest first inside each arm keeps left padding small; the order does not use labels.
    order = {"direct": 0, "ledger": 1, "reason": 2}
    jobs.sort(key=lambda r: (order[r["arm"]], -len(r["prompt"]), r["id"]))
    meta = dict(
        split=split, caps=CAP, batch=BATCH, deadline=DEADLINE, jobs=len(jobs), sha256=digest(jobs)
    )
    return subs, jobs, meta


def run(split, output, arms=("direct", "ledger", "reason")):
    _, jobs, meta = plan(split)
    if split == "final" and json.loads((ROOT / "plan.json").read_text()) != meta:
        raise ValueError("Prompts or cases differ from the frozen plan")
    infer(jobs, output, arms, DEADLINE)


def _generate(core, enc, group, arm, head, stops, tok, texts, encode, ab):
    import torch

    ids, mask, cache = enc["input_ids"], enc["attention_mask"], None
    made = [[] for _ in group]
    row = list(range(len(group)))  # unfinished rows still in the cache
    for _ in range(CAP[arm]):
        res = core(input_ids=ids, attention_mask=mask, past_key_values=cache, use_cache=True)
        cache = res.past_key_values
        nxt = (res.last_hidden_state[:, -1].float() @ head.T).argmax(-1).tolist()
        keep = [k for k, t in enumerate(nxt) if t not in stops]
        for k in keep:
            made[row[k]].append(nxt[k])
        if len(keep) < len(row):
            cache.batch_select_indices(torch.tensor(keep, dtype=torch.long))
            mask = mask[keep]
            row = [row[k] for k in keep]
        if not row:
            break
        ids = torch.tensor([[nxt[k]] for k in keep])
        mask = torch.cat([mask, mask.new_ones(len(row), 1)], 1)
    out = [
        dict(text=tok.decode(m), output_tokens=len(m), capped=i in row) for i, m in enumerate(made)
    ]
    # A capped baseline is not discarded: it gets one forced A/B readout.
    late = [i for i, r in enumerate(out) if arm == "reason" and final_letter(r["text"]) is None]
    if late:
        enc = encode([texts[i] + out[i]["text"] + "\nAnswer:" for i in late])
        z = core(**enc, use_cache=False).last_hidden_state[:, -1].float() @ head[ab].T
        for i, r in zip(late, z):
            out[i]["forced"] = float(r[0] - r[1])
    return out


def infer(jobs: list[dict[str, str]], output: Path, arms: tuple[str, ...], deadline: int) -> None:
    from neural_lab.capture import load
    from . import domains

    import torch

    tok, core, weight = load(domains.checkpoint("four", None), 4, "cpu")
    head = core.embed_tokens.weight.detach().float()
    ab = [tok.encode(" " + c, add_special_tokens=False)[0] for c in "AB"]
    stops = {tok.eos_token_id, tok.convert_tokens_to_ids("<|endoftext|>")}
    began = perf_counter()
    with output.open("x") as f:

        def emit(kind, **kw):
            print(
                json.dumps(dict(kind=kind, time=datetime.now(timezone.utc).isoformat(), **kw)),
                file=f,
                flush=True,
            )

        def chat(prompts):
            return [
                tok.apply_chat_template(
                    [dict(role="user", content=p)],
                    enable_thinking=False,
                    add_generation_prompt=True,
                    tokenize=False,
                )
                for p in prompts
            ]

        def encode(texts):
            return tok(texts, return_tensors="pt", padding=True, add_special_tokens=False)

        groups = []
        for arm in arms:
            rows = [j for j in jobs if j["arm"] == arm]
            groups += [rows[i : i + BATCH] for i in range(0, len(rows), BATCH)]
        for group in groups:
            if perf_counter() - began > deadline:
                emit("deadline", ids=[j["id"] for j in group])
                continue
            arm = group[0]["arm"]
            texts = chat([j["prompt"] for j in group])
            enc = encode(texts)
            sizes = enc["attention_mask"].sum(1).tolist()
            for j in group:
                emit("start", id=j["id"], prompt_sha256=sha256(j["prompt"].encode()).hexdigest())
            t0 = perf_counter()
            with torch.inference_mode():
                if arm == "direct":
                    z = core(**enc, use_cache=False).last_hidden_state[:, -1].float() @ weight.T
                    out = [dict(margin=float(r[0] - r[1])) for r in z]
                else:
                    out = _generate(core, enc, group, arm, head, stops, tok, texts, encode, ab)
            secs = perf_counter() - t0
            for j, r, n in zip(group, out, sizes, strict=True):
                emit("finish", id=j["id"], input_tokens=n, batch_seconds=round(secs, 4), **r)
            print(arm, len(group), round(secs, 1), flush=True)


def final_letter(text: str) -> Optional[str]:
    found = re.findall(r"Answer:\W*([AB])\b", text)
    return found[-1] if found else None


def _read_log(path, jobs):
    raw = path.read_bytes()
    done, started, costs = {}, [], {}
    pins = {j["id"]: sha256(j["prompt"].encode()).hexdigest() for j in jobs}
    arm_of = {j["id"]: j["arm"] for j in jobs}
    batches = {}
    for e in map(json.loads, raw.splitlines()):
        if e["kind"] == "start":
            if pins[e["id"]] != e["prompt_sha256"] or e["id"] in started:
                raise ValueError("Log does not match the plan")
            started.append(e["id"])
        elif e["kind"] == "finish":
            if e["id"] not in started or e["id"] in done:
                raise ValueError("Unexpected outcome")
            done[e["id"]] = e
            c = costs.setdefault(
                arm_of[e["id"]], dict(calls=0, input_tokens=0, output_tokens=0, seconds=0)
            )
            c["calls"] += 1
            c["input_tokens"] += e["input_tokens"]
            c["output_tokens"] += e.get("output_tokens", 1)
            batches[arm_of[e["id"]], e["batch_seconds"]] = e["batch_seconds"]
    for (arm, _), t in batches.items():
        costs[arm]["seconds"] = round(costs[arm]["seconds"] + t, 1)
    return raw, done, started, costs


def score(split, path):
    subs, jobs, meta = plan(split)
    raw, done, started, costs = _read_log(path, jobs)
    rows = []
    for s in subs:
        led = done.get(s["subject"] + "/ledger")
        for k, v in enumerate(s["values"]):
            key = f"{s['subject']}/{k}"
            claim = s["template"].format(v)
            direct, reason = done.get(key + "/direct"), done.get(key + "/reason")
            r = dict(id=key, domain=s["domain"], gold="AB"[k])
            r["direct"] = verdict(direct["margin"]) if direct else "review"
            r["reason"] = "review"
            if reason:
                r["reason"] = final_letter(reason["text"]) or verdict(reason["forced"])
            r["ledger"] = judge(s, led["text"], v) if led else "review"
            r["confirmed"] = r["ledger"] if r["ledger"] == r["direct"] else "review"
            # Exactly what 120 would do here: closed grammars for five domains, else one pass.
            r["rules120"] = (
                check(s["domain"], s["facts"], claim) if s["domain"] in CHECKS else r["direct"]
            )
            rows.append(r)

    def tally(part):
        return {
            a: dict(
                correct=sum(r[a] == r["gold"] for r in part),
                false_support=sum(r[a] == "A" and r["gold"] == "B" for r in part),
                false_reject=sum(r[a] == "B" and r["gold"] == "A" for r in part),
                review=sum(r[a] == "review" for r in part),
                total=len(part),
            )
            for a in ARMS
        }

    domains = {d: tally([r for r in rows if r["domain"] == d]) for d in TASKS}
    overall = tally(rows)
    best = max(overall[a]["correct"] for a in ("rules120", "direct", "reason"))
    led = overall["ledger"]
    return dict(
        split=split,
        plan=meta["sha256"],
        log_sha256=sha256(raw).hexdigest(),
        accounting=dict(planned=len(jobs), started=len(started), finished=len(done), costs=costs),
        overall=overall,
        domains=domains,
        green={
            a: [d for d in TASKS if domains[d][a]["correct"] == domains[d][a]["total"]]
            for a in ARMS
        },
        paired_vs={
            b: dict(
                Counter(
                    ("ledger_only" if r["ledger"] == r["gold"] else "baseline_only")
                    for r in rows
                    if (r["ledger"] == r["gold"]) != (r[b] == r["gold"])
                )
            )
            for b in ("rules120", "direct", "reason")
        },
        misses=[r for r in rows if any(r[a] != r["gold"] for a in ("direct", "reason", "ledger"))],
        all_green=all(
            domains[d]["ledger"]["correct"] == domains[d]["ledger"]["total"] for d in TASKS
        ),
        improved=led["correct"] > best and led["false_support"] == 0,
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("freeze", "run", "write", "audit"))
    p.add_argument("--split", choices=("dev", "final"), default="final")
    a = p.parse_args()
    log = ROOT / f"{a.split}.jsonl"
    # Keep the pre-correction results next to, not underneath, the rescored log.
    dest = ROOT / f"{a.split}-rescored.json"
    if a.action == "freeze":
        with (ROOT / "plan.json").open("x") as f:
            json.dump(plan("final")[2], f, indent=2, sort_keys=True)
    elif a.action == "run":
        # Development reruns get their own log and touch only the ledger arm.
        again = a.split == "dev" and log.exists()
        run(a.split, ROOT / "dev-2.jsonl" if again else log, *([("ledger",)] if again else []))
    else:
        data = score(a.split, log)
        if a.action == "write":
            with dest.open("x") as f:
                print(json.dumps(data, indent=2, sort_keys=True), file=f)
        if json.loads(dest.read_text()) != data:
            raise ValueError("Results changed")
        print(
            json.dumps(
                {k: data[k] for k in ("accounting", "overall", "green", "all_green", "improved")},
                indent=1,
            )
        )
