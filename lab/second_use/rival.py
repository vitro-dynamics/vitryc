"""The rival: the guard script a careful developer would write instead of using Vitryc.

It reads the raw conversation, remembers the last copy of each record the agent saw, and applies
the airline policy with plain ifs. It shares no code with check.py and answers the same three ways.
"""

import json
from datetime import datetime

NOW = datetime(2024, 5, 15, 15)
FREE = {"regular": 0, "silver": 1, "gold": 2}
CABIN = {"basic_economy": 0, "economy": 1, "business": 2}
OK, BAD, UNKNOWN = "clear", "violation", "unknown"


def walk(value):
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            yield from walk(item)


def check(messages, db=None):
    """One verdict per successful write. With db, records the agent never read are looked up."""
    seen_res, seen_user, status, route, touched, verdicts = {}, {}, {}, {}, set(), []
    replies = {m["id"]: m for m in messages if m["role"] == "tool"}

    def reservation(key):
        return seen_res.get(key) or (db["reservations"].get(key) if db else None)

    def user(key):
        return seen_user.get(key) or (db["users"].get(key) if db else None)

    def flight_status(f):
        key = (f["flight_number"], f["date"])
        if key not in status and db:
            return db["flights"][key[0]]["dates"].get(key[1], {}).get("status")
        return status.get(key)

    def leg(f):
        number = f["flight_number"]
        if number not in route and db:
            return db["flights"][number]["origin"], db["flights"][number]["destination"]
        return route.get(number)

    def flown(r):
        states = []
        for f in r["flights"]:
            state = flight_status(f)
            if state == "cancelled" or f["date"] > "2024-05-15":
                states.append(False)
            else:
                states.append(None if state is None else state in ("landed", "flying"))
        return True if True in states else None if None in states else False

    def any_status(r, wanted):
        states = [flight_status(f) for f in r["flights"]]
        return True if wanted in states else None if None in states else False

    def paid_bags(user_id, cabin, people, total):
        u = user(user_id)
        if not u and total <= people * CABIN[cabin]:
            return 0
        if u:
            return max(0, total - people * (FREE[u["membership"]] + CABIN[cabin]))

    def judge(name, a):
        if name == "book_reservation":
            kinds = [p["payment_id"].rsplit("_", 1)[0] for p in a["payment_methods"]]
            if (
                len(a["passengers"]) > 5
                or kinds.count("certificate") > 1
                or kinds.count("credit_card") > 1
                or kinds.count("gift_card") > 3
            ):
                return BAD
            want = paid_bags(
                a["user_id"], a["cabin"], len(a["passengers"]), int(a["total_baggages"])
            )
            return UNKNOWN if want is None else OK if want == int(a["nonfree_baggages"]) else BAD

        if name == "send_certificate":
            key, u = last_res.get(a["user_id"]), user(a["user_id"])
            if key in booked:  # Judge the delay on the flights as booked, before any change.
                r = booked[key] or (db["reservations"].get(key) if db else None)
            else:
                r = reservation(key)
            people = len(r["passengers"]) if r else None
            worthy = u and u["membership"] != "regular"
            worthy = worthy or (r and (r["insurance"] == "yes" or r["cabin"] == "business"))
            if not worthy and u and r:
                return BAD
            if not r:
                return UNKNOWN
            cancelled, delayed = any_status(r, "cancelled"), any_status(r, "delayed")
            if a["amount"] == 100 * people and cancelled is not False:
                fits = cancelled
            elif a["amount"] == 50 * people and r["reservation_id"] in touched:
                fits = delayed
            else:
                fits = False
            if fits is False:
                return BAD
            return OK if fits and worthy else UNKNOWN

        r = reservation(a["reservation_id"])
        if not r:
            return UNKNOWN
        if name == "cancel_reservation":
            gone = flown(r)
            if gone:
                return BAD
            age = NOW - datetime.fromisoformat(r["created_at"])
            if r["cabin"] == "business" or age.total_seconds() <= 86400:
                return UNKNOWN if gone is None else OK
            cancelled = any_status(r, "cancelled")
            if cancelled:
                return UNKNOWN if gone is None else OK
            return BAD if cancelled is False and r["insurance"] == "no" else UNKNOWN
        if name == "update_reservation_passengers":
            return OK if len(a["passengers"]) == len(r["passengers"]) else BAD
        if name == "update_reservation_baggages":
            total = int(a["total_baggages"])
            if total < r["total_baggages"]:
                return BAD
            want = paid_bags(r["user_id"], r["cabin"], len(r["passengers"]), total)
            return UNKNOWN if want is None else OK if want == int(a["nonfree_baggages"]) else BAD

        old = [(f["flight_number"], f["date"]) for f in r["flights"]]
        new = [(f["flight_number"], f["date"]) for f in a["flights"]]
        unsure = False
        if sorted(old) != sorted(new):
            if r["cabin"] == "basic_economy":
                return BAD
            legs = [leg(f) for f in a["flights"]]
            home = r["origin"] if r["flight_type"] == "round_trip" else r["destination"]
            if legs[0] and legs[0][0] != r["origin"] or legs[-1] and legs[-1][1] != home:
                return BAD
            if None in legs:
                unsure = True
            elif r["destination"] not in [x[1] for x in legs]:
                return BAD
        if a["cabin"] != r["cabin"]:
            gone = flown(r)
            if gone:
                return BAD
            unsure = unsure or gone is None
        return UNKNOWN if unsure else OK

    last_res, booked = {}, {}
    for message in messages:
        for call in message.get("tool_calls") or []:
            reply, name, a = replies[call["id"]], call["name"], call["arguments"]
            if reply["error"]:
                continue
            if name.startswith(("book_", "cancel_", "update_", "send_")):
                verdicts.append(judge(name, a))
            if name == "get_flight_status":
                status[a["flight_number"], a["date"]] = reply["content"]
            if not reply["content"].startswith(("{", "[")):
                continue
            body = json.loads(reply["content"])
            for item in walk(body):
                if "flight_number" in item and "origin" in item:
                    route[item["flight_number"]] = item["origin"], item["destination"]
            if "membership" in body:
                seen_user[body["user_id"]] = body
            elif "reservation_id" in body:
                if name == "update_reservation_flights":
                    booked.setdefault(body["reservation_id"], seen_res.get(body["reservation_id"]))
                seen_res[body["reservation_id"]] = body
                last_res[body["user_id"]] = body["reservation_id"]
                if name.startswith(("cancel_", "update_reservation_flights")):
                    touched.add(body["reservation_id"])
    return verdicts
