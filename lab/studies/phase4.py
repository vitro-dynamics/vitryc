"""Experiments 37–44. Constructed development cases, not independent validation."""

from copy import deepcopy
import json
from pathlib import Path
from itertools import permutations, product

from vitryc.authorization.chains import alternatives, trace
from vitryc.rules.policy import evaluate
from vitryc.rules.strategy import challenge, compile_plan, follow


def shipping():
    return {
        "known": {"urgent": "rush", "approved": "yes", "limit": 50},
        "rules": {
            "if": [
                ["Rush shipment", "eq", "mode", "urgent"],
                {
                    "any": [
                        ["Manager approved", "eq", "manager", "approved"],
                        ["Duty officer approved", "eq", "duty", "approved"],
                    ]
                },
                ["Standard shipment within limit", "le", "weight", "limit"],
            ]
        },
        "sources": {
            "mode": {"choices": ["rush", "standard"], "cost": 1, "exposure": 0},
            "manager": {"choices": ["yes", "no"], "cost": 1, "exposure": 5},
            "duty": {"choices": ["yes", "no"], "cost": 3, "exposure": 1},
            "weight": {"choices": [40, 60], "cost": 2, "exposure": 1},
        },
        "permitted": ["mode", "manager", "duty", "weight"],
    }


def synthesis():
    model = shipping()
    return {"model": model, "compiled": compile_plan(model)}


def nested():
    model = shipping()
    cases = [
        dict(mode="rush", manager="no"),
        dict(mode="rush", duty="yes"),
        dict(mode="standard", weight=60),
        dict(manager="yes", weight=40),
        dict(manager="no", duty="no", weight=60),
    ]
    return [
        {"answers": row, "finding": evaluate(model["rules"], {**model["known"], **row})}
        for row in cases
    ]


def shipment_chain():
    claim = {
        "scope": "order-52",
        "effect": "E1",
        "issuer": "operations",
        "action": "ship",
        "target": "parcel-13",
    }
    rows = [
        dict(
            id="G1",
            kind="grant",
            source="approval",
            issuer="operations",
            subject="planner",
            at=100,
            until=200,
            actions=["pack", "ship"],
        ),
        dict(
            id="D1",
            kind="delegate",
            source="coordinator",
            parent="G1",
            issuer="planner",
            subject="dispatcher",
            at=110,
            until=180,
            actions=["ship"],
        ),
        dict(
            id="D2",
            kind="delegate",
            source="coordinator",
            parent="D1",
            issuer="dispatcher",
            subject="warehouse",
            at=115,
            until=170,
            actions=["ship"],
        ),
        dict(
            id="A1",
            kind="action",
            source="executor",
            parent="D2",
            actor="warehouse",
            at=125,
            action="ship",
        ),
        dict(id="E1", kind="effect", source="destination", parent="A1", at=130, action="ship"),
    ]
    return {
        "claim": claim,
        "records": [dict(row, scope=claim["scope"], target=claim["target"]) for row in rows],
    }


def chain_cases():
    original = shipment_chain()

    def edit(index, **kwargs):
        case = deepcopy(original)
        case["records"][index].update(kwargs)
        return case

    missing = deepcopy(original)
    missing["records"].pop(1)
    conflict = deepcopy(original)
    conflict["records"].append(dict(original["records"][-1], source="replica", target="parcel-99"))
    extra = deepcopy(original)
    extra["records"].extend(
        [
            dict(original["records"][1], scope="other-order"),
            dict(original["records"][2], source="untrusted"),
            original["records"][-1],
        ]
    )
    return {
        "Intact chain": original,
        "Missing delegation": missing,
        "Conflicting effects": conflict,
        "Expanded authority": edit(2, actions=["ship", "refund"]),
        "Different executor": edit(3, actor="substitute"),
        "Execution at expiry": edit(2, until=125),
        "Late parent": edit(2, at=129),
        "Cycle": edit(1, parent="D2"),
        "Wrong destination target": edit(4, target="parcel-99"),
        "Unrelated records and redelivery": extra,
    }


def join():
    cases = chain_cases()
    return {
        name: trace(cases[name])
        for name in ("Intact chain", "Missing delegation", "Unrelated records and redelivery")
    }


def disagreement():
    return alternatives(chain_cases()["Conflicting effects"])


def privacy():
    model = shipping()
    restricted = {**model, "permitted": ["mode", "duty", "weight"]}
    return {
        "cost_first": compile_plan(model),
        "exposure_first": compile_plan(model, "exposure"),
        "no_manager_access": compile_plan(restricted),
    }


def lineage():
    return {name: trace(document) for name, document in chain_cases().items()}


def strategy_comparison():
    model = shipping()
    plan = compile_plan(model)
    keys = list(model["sources"])
    answers = [
        dict(zip(keys, values))
        for values in product(*(v["choices"] for v in model["sources"].values()))
    ]

    def score(order=None, skip_irrelevant=False):
        payments = exposure = reads = wrong = unknown = 0
        for row in answers:
            if order is None:
                status, path = follow(plan, row)
            else:
                # The hand-coded strategy observes mode first, then branches on that paid read.
                path, visible = [], dict(model["known"])
                for key in ("mode", "manager", "duty", "weight") if order == "manual" else order:
                    if (
                        order == "manual"
                        and key in ("manager", "duty")
                        and visible["mode"] == "standard"
                    ):
                        continue
                    if skip_irrelevant and key not in evaluate(model["rules"], visible)["next"]:
                        continue
                    path.append(key)
                    visible[key] = row[key]
                    status = evaluate(model["rules"], visible)["status"]
                    if status != "unknown":
                        break
            good = (
                (row["manager"] == "yes" or row["duty"] == "yes")
                if row["mode"] == "rush"
                else row["weight"] <= 50
            )
            if status == "unknown":
                unknown += 1
            elif (status == "clear") != good:
                wrong += 1
            reads += len(path)
            payments += sum(model["sources"][k]["cost"] for k in path)
            exposure += sum(model["sources"][k]["exposure"] for k in path)
        return {
            "cost": payments,
            "exposure": exposure,
            "reads": reads,
            "wrong": wrong,
            "unknown": unknown,
        }

    fixed = [{"order": list(order), **score(order)} for order in permutations(keys)]
    return {
        "histories": len(answers),
        "compiled": score(),
        "handwritten": score("manual"),
        "best_fixed_by_cost": min(fixed, key=lambda v: v["cost"]),
        "orders_tested": len(fixed),
        "declaration_order_skipping_irrelevant": score(keys, skip_irrelevant=True),
    }


def booking_challenge():
    model = {
        "known": {"allowed": "yes", "threshold": 80},
        "rules": {
            "all": [
                ["Venue approved", "eq", "venue", "allowed"],
                {
                    "any": [
                        ["Small enough", "le", "guests", "threshold"],
                        ["Overflow room booked", "eq", "overflow", "allowed"],
                    ]
                },
            ]
        },
        "sources": {
            "venue": {"choices": ["yes", "no"], "cost": 3, "exposure": 1},
            "guests": {"choices": [80, 81], "cost": 1, "exposure": 2},
            "overflow": {"choices": ["yes", "no"], "cost": 4, "exposure": 1},
        },
        "permitted": ["venue", "guests", "overflow"],
    }
    trials = [
        {"answers": {"venue": v, "guests": n, "overflow": o}, "expected": label}
        for v, n, o, label in [
            ("yes", 80, "no", "clear"),
            ("yes", 81, "no", "violation"),
            ("yes", 81, "yes", "clear"),
            ("no", 80, "yes", "violation"),
        ]
    ]
    return {"model": model, "trials": trials}


def blind_case():
    return json.loads(Path(__file__).with_name("blind.json").read_text(encoding="utf-8"))


def playbooks():
    return {
        title: {objective: compile_plan(model, objective) for objective in ("cost", "exposure")}
        for title, model in (
            ("Dog daycare", blind_case()["model"]),
            ("Shipment approval", shipping()),
        )
    }


def transfer_check():
    doc = blind_case()
    result = challenge(doc)
    model = doc["model"]

    # Post-hoc comparator: allow a fixed priority list to skip observations no longer relevant.
    def score(order):
        reads = cost = wrong = 0
        for trial in doc["trials"]:
            visible = dict(model["known"])
            for key in order:
                if key in evaluate(model["rules"], visible)["next"]:
                    visible[key] = trial["answers"][key]
                    reads += 1
                    cost += model["sources"][key]["cost"]
            wrong += evaluate(model["rules"], visible)["status"] != trial["expected"]
        return {"order": list(order), "reads": reads, "cost": cost, "disagreements": wrong}

    orders = [score(order) for order in permutations(model["sources"])]
    path = [key for t in result["trials"] for key in t["reads"]]
    return {
        "scope": "Independently model-authored, synthetic dog daycare policy. Frozen solver 31b4dbc, not a field trial.",
        "command": "vitryc challenge vitryc/studies/blind.json",
        "compiled_cost": sum(model["sources"][key]["cost"] for key in path),
        "calls_per_field": {key: path.count(key) for key in model["sources"]},
        "best_hindsight_priority_with_skips": min(orders, key=lambda o: o["cost"]),
        "blind": result,
        "development_booking_control": challenge(booking_challenge()),
    }
