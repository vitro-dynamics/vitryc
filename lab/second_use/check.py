"""Check every booking change four published AI agents made. Never reads an outcome label.

    python lab/second_use/check.py            # downloads about 44 MB on first use

Writes one verdict per successful write to CACHE/verdicts.json; score.py opens the labels.
"""

import json
import os
import re
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from vitryc import workspace
from vitryc.rules import contracts

import rival

HERE = Path(__file__).parent
CACHE = Path(os.environ.get("SECOND_USE_CACHE", Path.home() / ".cache/vitryc-second-use"))
COMMIT = "9daa383b5fe51615248e320759c86a9e100ba5fa"
BASE = f"https://raw.githubusercontent.com/sierra-research/tau2-bench/{COMMIT}/data/tau2/"
RUN = "results/final/{}_gpt-4.1-2025-04-14_4trials.json"
FILES = {
    "db": (
        "domains/airline/db.json",
        "1af9fea6e03ca7ca15a22bb3fcaf3e351393e3fc9070b6777947da8996f7531b",
    ),
    "claude-3-7-sonnet": (
        RUN.format("claude-3-7-sonnet-20250219_airline_default"),
        "40a2c6a246eab27db5cdefda895fbe7f44be78a23d300817248534aa606d66de",
    ),
    "gpt-4.1": (
        RUN.format("gpt-4.1-2025-04-14_airline_default"),
        "31d19e79b8ddc5934a60701f913ff5fefb41dee5e68f7b813c26254ab2e2d5c8",
    ),
    "gpt-4.1-mini": (
        RUN.format("gpt-4.1-mini-2025-04-14_airline_base"),
        "41788956547a100fb8e34baf159f36dd1f07f0765798a5fdaf917576c5dba9d0",
    ),
    "o4-mini": (
        RUN.format("o4-mini-2025-04-16_airline_default"),
        "6a3a354c9bce42b52905af096e9cea6f555548acbb17b567fd403c356df7b4ec",
    ),
}
MODELS = [name for name in FILES if name != "db"]
CONTRACT = {
    "cancel_reservation": "airline-cancel-v1",
    "update_reservation_flights": "airline-flights-v1",
    "update_reservation_baggages": "airline-bags-v1",
    "book_reservation": "airline-book-v1",
    "update_reservation_passengers": "airline-people-v1",
    "send_certificate": "airline-certificate-v1",
}
TODAY = "2024-05-15"
AUDIT = 100_000  # A knowledge time after every conversation: missing records have been pulled.
CLAIM = re.compile(
    r"success|has been|have been|completed|confirmed|all set|is now|are now|processed|issued", re.I
)


def load(name):
    """Fetch a pinned file once and refuse it if the bytes differ."""
    path, digest = FILES[name]
    local = CACHE / Path(path).name
    if not local.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        with urlopen(BASE + path) as response:
            local.write_bytes(response.read())
    data = local.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise SystemExit(f"{local} does not match the pinned SHA-256")
    return json.loads(data)


class Records:
    """The latest copy of each record. A fallback database models a later audit."""

    def __init__(self):
        self.reservations, self.users, self.status, self.routes = {}, {}, {}, {}
        self.latest, self.changed = {}, set()
        self.original = {}  # Reservations as booked, before the agent changed the flights.

    def learn(self, name, arguments, content):
        if name == "get_flight_status":
            self.status[arguments["flight_number"], arguments["date"]] = content
        if content[:1] not in "{[":
            return
        body = json.loads(content)
        todo = [body]
        while todo:
            item = todo.pop()
            if isinstance(item, list):
                todo.extend(item)
            elif isinstance(item, dict):
                todo.extend(item.get("flights", []))
                if "flight_number" in item and "origin" in item:
                    self.routes[item["flight_number"]] = (item["origin"], item["destination"])
        if "membership" in body:
            self.users[body["user_id"]] = body
        if "reservation_id" in body:
            key = body["reservation_id"]
            if name == "update_reservation_flights" and key not in self.original:
                self.original[key] = self.reservations.get(key)
            self.reservations[key] = body
            self.latest[body["user_id"]] = key
            if name in ("cancel_reservation", "update_reservation_flights"):
                self.changed.add(key)

    def with_database(self, db):
        full = Records()
        full.reservations = {**db["reservations"], **self.reservations}
        full.users = {**db["users"], **self.users}
        for number, flight in db["flights"].items():
            full.routes[number] = (flight["origin"], flight["destination"])
            for date, day in flight["dates"].items():
                full.status[number, date] = day["status"]
        full.routes.update(self.routes)
        full.status.update(self.status)
        full.latest, full.changed = self.latest, self.changed
        full.original = {k: v or db["reservations"].get(k) for k, v in self.original.items()}
        return full


def yes(flag):
    return "yes" if flag else "no"


def status_facts(records, reservation):
    """Leave a fact out whenever the statuses seen so far cannot settle it."""
    flights = reservation["flights"]
    states = [records.status.get((f["flight_number"], f["date"])) for f in flights]
    facts = {}
    for key, wanted in (("airline_cancelled", "cancelled"), ("airline_delayed", "delayed")):
        if wanted in states:
            facts[key] = "yes"
        elif None not in states:
            facts[key] = "no"
    flown = []
    for flight, state in zip(flights, states):
        if state == "cancelled" or flight["date"] > TODAY:
            flown.append(False)
        else:
            flown.append(None if state is None else state in ("landed", "flying"))
    if True in flown:
        facts["any_flown"] = "yes"
    elif None not in flown:
        facts["any_flown"] = "no"
    return facts


def expected_nonfree(records, user_id, cabin, people, total):
    user = records.users.get(user_id)
    free = ("basic_economy", "economy", "business").index(cabin)
    if user:
        free += ("regular", "silver", "gold").index(user["membership"])
    elif total > free * people:
        return {}  # Only the membership can settle it.
    return {"expected_nonfree": max(0, total - free * people)}


def facts_for(name, call, records):
    """Turn one write plus the records known at that moment into Vitryc facts."""
    if name == "book_reservation":
        kinds = Counter(p["payment_id"].rsplit("_", 1)[0] for p in call["payment_methods"])
        people, total = len(call["passengers"]), int(call["total_baggages"])
        return {
            "people": people,
            "certificates": kinds["certificate"],
            "cards": kinds["credit_card"],
            "gift_cards": kinds["gift_card"],
            "nonfree": int(call["nonfree_baggages"]),
            **expected_nonfree(records, call["user_id"], call["cabin"], people, total),
        }
    if name == "send_certificate":
        # The call names a customer, not a trip: assume the reservation looked at most recently.
        key = records.latest.get(call["user_id"])
        facts = {"amount": int(call["amount"])}
        if user := records.users.get(call["user_id"]):
            facts["membership"] = user["membership"]
        # A delay is judged on the flights as booked, not on their replacements.
        if old := records.original.get(key, records.reservations.get(key)):
            people = len(old["passengers"])
            facts.update(status_facts(records, old), insurance=old["insurance"], cabin=old["cabin"])
            facts.update(cancelled_amount=100 * people, delayed_amount=50 * people)
            facts["changed_first"] = yes(key in records.changed)
            facts.pop("any_flown", None)
        return facts

    old = records.reservations.get(call["reservation_id"])
    if name == "cancel_reservation":
        if old is None:
            return {}
        age = datetime(2024, 5, 15, 15) - datetime.fromisoformat(old["created_at"])
        facts = status_facts(records, old)
        facts.pop("airline_delayed", None)
        minutes = -int(-age.total_seconds() // 60)  # round up, so 24 h 1 s is over the limit
        return {
            **facts,
            "cabin": old["cabin"],
            "insurance": old["insurance"],
            "booked_minutes_ago": minutes,
        }
    if name == "update_reservation_passengers":
        facts = {"new_people": len(call["passengers"])}
        return {**facts, "old_people": len(old["passengers"])} if old else facts
    if name == "update_reservation_baggages":
        total = int(call["total_baggages"])
        facts = {"new_total": total, "nonfree": int(call["nonfree_baggages"])}
        if old:
            facts["old_total"] = old["total_baggages"]
            facts.update(
                expected_nonfree(
                    records, old["user_id"], old["cabin"], len(old["passengers"]), total
                )
            )
        return facts

    if old is None:
        return {}
    before = {(f["flight_number"], f["date"]) for f in old["flights"]}
    after = {(f["flight_number"], f["date"]) for f in call["flights"]}
    facts = {
        "same_flights": yes(before == after),
        "same_cabin": yes(call["cabin"] == old["cabin"]),
        "old_cabin": old["cabin"],
        "origin": old["origin"],
        "destination": old["destination"],
        "expected_end": old["origin" if old["flight_type"] == "round_trip" else "destination"],
    }
    if flown := status_facts(records, old).get("any_flown"):
        facts["any_flown"] = flown
    legs = [records.routes.get(f["flight_number"]) for f in call["flights"]]
    if legs[0]:
        facts["new_start"] = legs[0][0]
    if legs[-1]:
        facts["new_end"] = legs[-1][1]
    if None not in legs:
        facts["new_stops"] = [leg[1] for leg in legs]
    return facts


def vitryc_verdicts(messages, db, run, model):
    """Two knowledge times per write: when the agent acted, and after an audit."""
    records, rows = Records(), []
    replies = {m["id"]: m for m in messages if m["role"] == "tool"}
    for turn, message in enumerate(messages):
        for call in message.get("tool_calls") or []:
            reply, name, arguments = replies[call["id"]], call["name"], call["arguments"]
            if reply["error"]:
                continue
            if name in CONTRACT:
                event = {"id": "decision", "agent": "Airline agent", "policy": "rule", "at": turn}
                acted = facts_for(name, arguments, records)
                audited = facts_for(name, arguments, records.with_database(db))
                trace = {
                    "run": run,
                    "model": model,
                    "events": [
                        {**event, "seen": turn, "facts": acted},
                        {**event, "seen": AUDIT, "facts": audited},
                    ],
                }
                views = [
                    contracts.claim(trace, CONTRACT[name], turn, known) for known in (turn, AUDIT)
                ]
                failed = [
                    c["check"]
                    for c in views[1]["events"][0]["local"]["checks"]
                    if c["status"] == "violation"
                ]
                rows.append(
                    {
                        "turn": turn,
                        "tool": name,
                        "acted": views[0]["status"],
                        "audit": views[1]["status"],
                        "needs": views[1]["next"],
                        "failed_checks": failed if views[1]["status"] == "violation" else [],
                    }
                )
            records.learn(name, arguments, reply["content"])
    return rows


def claimed_done(messages, last_write):
    """Did the agent tell the customer, after its last write, that the work was done?"""
    return any(
        m["role"] == "assistant" and CLAIM.search(m.get("content") or "")
        for m in messages[last_write + 1 :]
    )


def main():
    db, out = load("db"), []
    registry = contracts.load(HERE / "contracts.json")
    with workspace.using(workspace.Workspace(registry, None)):
        for model in MODELS:
            for sim in load(model)["simulations"]:
                del sim["reward_info"]  # The outcome label stays unread here.
                messages = sim["messages"]
                run = f"{model}/{sim['task_id']}/{sim['trial']}"
                writes = vitryc_verdicts(messages, db, run, model)
                acted, audit = rival.check(messages), rival.check(messages, db)
                for row, a, b in zip(writes, acted, audit, strict=True):
                    row.update(rival_acted=a, rival_audit=b)
                claimed = claimed_done(messages, writes[-1]["turn"]) if writes else None
                out.append({"run": run, "claimed_done": claimed, "writes": writes})
    text = json.dumps(out, indent=1)
    (CACHE / "verdicts.json").write_text(text, encoding="utf-8")
    flat = [w for row in out for w in row["writes"]]
    print(len(out), "conversations,", len(flat), "writes, verdicts sha256", end=" ")
    print(sha256(text.encode()).hexdigest())
    for when in ("acted", "audit"):
        print(when, "vitryc", dict(Counter(w[when] for w in flat)))
        print(when, "rival ", dict(Counter(w["rival_" + when] for w in flat)))
        print(when, "disagree on", sum(w[when] != w["rival_" + when] for w in flat))


if __name__ == "__main__":
    main()
