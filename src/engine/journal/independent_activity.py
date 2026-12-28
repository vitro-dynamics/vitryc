"""Independent synthetic activity for experiment 54: cold-chain lab-kit fulfillment.

Provenance: written from the documented event contract only, without reading or
running the engine, the verifier or earlier experiments. Everything is synthetic
and deterministic: no randomness, clock, model or network.

Small agents act on a simulated world and each records one *local* check. A
failed check does not stop later agents, and is not copied into their facts, so
a verdict has to come from lineage. Required flow (-> means "is required by"):

    slot -> stock -> cold ----------+
    slot -> stock --+               |
    slot -> calib --+-> pack -------+-> dispatch -> delivery
    slot -> courier ----------------+
    weather -> advisory  ..context link only..>  dispatch

The expected statuses in MANUAL_LABELS were assigned by hand from each story.
They are never computed from the generated graph.
"""

RULE = "rule-v1"

# A world in which every check passes. Scenarios override single measurements.
WORLD = {
    "slot_capacity": 4, "slot_booked": 3,
    "units_ordered": 8, "units_on_hand": 20,
    "scale_drift_mg": 1, "cold_room_c": 4,
    "seal_count": 2, "courier_licensed": True,
    "wind_kph": 15, "manifest_signed": True, "recipient_signed": True,
}


# Each agent reads the world and a board of {node id: completion time}, then
# returns (node id, agent, time, required parents, context links, passed).

def scheduler(world, board, start):
    return ("slot", "scheduler", start, [], [],
            world["slot_booked"] <= world["slot_capacity"])


def forecaster(world, board, start):
    return ("weather", "forecaster", start + 1, [], [], world["wind_kph"] <= 50)


def stock_checker(world, board, start):
    return ("stock", "stock-checker", board["slot"] + 2, ["slot"], [],
            world["units_on_hand"] >= world["units_ordered"])


def calibrator(world, board, start):
    return ("calib", "calibrator", board["slot"] + 3, ["slot"], [],
            abs(world["scale_drift_mg"]) <= 5)


def route_advisor(world, board, start):
    return ("advisory", "route-advisor", board["weather"] + 2, ["weather"], [],
            world["wind_kph"] <= 40)


def courier_desk(world, board, start):
    return ("courier", "courier-desk", board["slot"] + 4, ["slot"], [],
            world["courier_licensed"])


def cold_room_monitor(world, board, start):
    return ("cold", "cold-room-monitor", board["stock"] + 2, ["stock"], [],
            2 <= world["cold_room_c"] <= 8)


def packer(world, board, start):
    ready = max(board["stock"], board["calib"])
    return ("pack", "packer", ready + world["units_ordered"] // 4,
            ["stock", "calib"], [], world["seal_count"] >= 2)


def dispatcher(world, board, start):
    ready = max(board["pack"], board["courier"], board["cold"])
    return ("dispatch", "dispatcher", ready + 1,
            ["pack", "courier", "cold"], ["advisory"], world["manifest_signed"])


def receiver(world, board, start):
    return ("delivery", "receiver", board["dispatch"] + 6, ["dispatch"], [],
            world["recipient_signed"])


AGENTS = (scheduler, forecaster, stock_checker, calibrator, route_advisor,
          courier_desk, cold_room_monitor, packer, dispatcher, receiver)
AGENT_FOR = dict(zip(("slot", "weather", "stock", "calib", "advisory", "courier",
                      "cold", "pack", "dispatch", "delivery"), AGENTS))


def _event(record, seen):
    node, agent, at, requires, links, passed = record
    return {"id": node, "agent": agent, "policy": RULE, "at": at, "seen": seen,
            "requires": requires, "links": links,
            "facts": {"observed": "ok" if passed else "failed"}}


def _simulate(name, start, world, late, revisions):
    """Run the agents once, then append re-measurements of earlier activities.

    late: {node: reporting lag}, where the usual lag is 1.
    revisions: [(node, seen offset from start, corrected measurements)].
    """
    world = dict(WORLD, **world)
    board, events = {}, []
    for agent in AGENTS:
        record = agent(world, board, start)
        board[record[0]] = record[2]
        events.append(_event(record, record[2] + late.get(record[0], 1)))
    for node, seen_offset, corrected in revisions:
        # Same activity, same time and parents: only the measurement changes.
        record = AGENT_FOR[node](dict(world, **corrected), board, start)
        events.append(_event(record, start + seen_offset))
    return {
        "run": "exp54-coldchain-" + name, "engine": "dag-v1", "model": "sim-v1",
        "policies": {RULE: {
            "rules": [["description", "eq", "observed", "expected"]],
            "known": {"expected": "ok"}}},
        "events": events,
    }


# name, target, event cutoff, knowledge cutoff (offsets from start), world
# overrides, reporting lags, revisions. Unlagged work is all seen by offset 20.
Revision = tuple[str, int, dict[str, int]]
Scenario = tuple[str, str, int, int, dict[str, int], dict[str, int], list[Revision]]
SCENARIOS: tuple[Scenario, ...] = (
    ("all-clear", "delivery", 30, 30, {}, {}, []),
    ("storm-context-only", "delivery", 30, 30, {"wind_kph": 80}, {}, []),
    ("scale-out-of-tolerance", "delivery", 30, 30, {"scale_drift_mg": 9}, {}, []),
    ("cold-log-outstanding", "delivery", 30, 30,
     {"cold_room_c": 12}, {"cold": 40}, []),
    ("cold-log-arrived-bad", "delivery", 30, 60,
     {"cold_room_c": 12}, {"cold": 40}, []),
    ("stock-recount-corrected", "delivery", 30, 30,
     {"units_on_hand": 5}, {}, [("stock", 25, {"units_on_hand": 11})]),
    ("seal-audit-not-yet-known", "delivery", 30, 30,
     {"units_ordered": 12}, {}, [("pack", 45, {"seal_count": 1})]),
    ("seal-audit-known", "delivery", 30, 50,
     {"units_ordered": 12}, {}, [("pack", 45, {"seal_count": 1})]),
    ("bad-courier-calib-missing", "delivery", 30, 30,
     {"courier_licensed": False}, {"calib": 50}, []),
    ("before-delivery-happens", "delivery", 10, 60, {}, {}, []),
    ("pack-ignores-courier", "pack", 30, 30, {"courier_licensed": False}, {}, []),
    ("receipt-outstanding", "delivery", 30, 30,
     {"units_ordered": 16, "slot_booked": 5}, {"delivery": 35},
     [("slot", 22, {"slot_booked": 4})]),
)

# Hand-assigned oracle: (expected status, reason).
MANUAL_LABELS = {
    "all-clear": ("clear", "every required check is visible and passed"),
    "storm-context-only": ("clear", "only the linked weather branch failed"),
    "scale-out-of-tolerance": ("violation", "calibration fails behind packing"),
    "cold-log-outstanding": ("unknown", "the required cold log is not yet seen"),
    "cold-log-arrived-bad": ("violation", "the late cold log is seen and failed"),
    "stock-recount-corrected": ("clear", "the visible recount replaced a failure"),
    "seal-audit-not-yet-known": ("clear", "the failing audit is seen only later"),
    "seal-audit-known": ("violation", "the failing audit replaced the pass"),
    "bad-courier-calib-missing": (
        "violation", "a visible courier failure outranks missing calibration"),
    "before-delivery-happens": ("unknown", "the target is after the event cutoff"),
    "pack-ignores-courier": ("clear", "the courier is not an ancestor of packing"),
    "receipt-outstanding": ("unknown", "the target receipt is not yet seen"),
}


def trials():
    """Yield 12 (doc, target_id, event_cutoff, knowledge_cutoff, expected_status)."""
    for index, scenario in enumerate(SCENARIOS):
        name, target, event_cut, knowledge_cut, world, late, revisions = scenario
        start = 100 * (index + 1)
        doc = _simulate(name, start, world, late, revisions)
        yield (doc, target, start + event_cut, start + knowledge_cut,
               MANUAL_LABELS[name][0])
