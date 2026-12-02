"""Seating retest channels on this shift's stations.

The shift arrangement gives, per retest item, how many stations are open.  A
channel retested on a subset of items occupies one station of each item in that
subset, all at once; if it cannot get every item of a subset together it waits
whole for a later booking ("整组待约") instead of being partly seated.

Rules enforced here:

* accepted bookings already belong to the lighting technician and never move;
* keeping the current proposals is the baseline.  A proposal may switch to
  another minimal combination ("换约") only when the re-plan seats strictly more
  channels; proposals are weighted so that one proposal is worth more than any
  number of newcomers, and among equal total seats the plan that drops fewer
  proposals wins.  A channel that was seated is therefore never unseated just to
  make room for newcomers at the same total;
* the same run/channel never takes a second station on retry (the caller's
  unique key).
"""


def normalize(stations):
    return {key: int(value) for key, value in stations.items() if int(value) > 0}


def _remaining(capacity, items):
    rest = dict(capacity)
    for key in items:
        rest[key] = rest.get(key, 0) - 1
    return rest


def _fits(capacity, items):
    return all(capacity.get(key, 0) >= items.count(key) for key in items)


def _best(capacity, channels):
    """Seat the most channels, preferring to keep proposals, then calmest sets.

    ``channels`` are ``{"id", "candidates", "proposal"}`` with candidates
    ordered best-first.  The score maximised is, in order: proposals kept,
    total channels seated, then the smallest summed substituted score.  Returns
    ``(seats, held)``: seats maps channel id to its chosen candidate, held lists
    unseated channel ids.

    Exhaustive over subsets and combinations: a shift has at most a handful of
    retest channels and four items, so the exact optimum is cheap.
    """
    order = sorted(channels, key=lambda item: item["id"])
    total = len(order)
    best = {"kept": -1, "count": -1, "cost": None, "seats": {}, "held": []}

    def walk(index, capacity, seats, cost):
        if index == total:
            held = [item["id"] for item in order if item["id"] not in seats]
            kept = sum(1 for item in order
                       if item["id"] in seats and item["proposal"])
            score = (kept, len(seats))
            better = (score > (best["kept"], best["count"])
                      if best["kept"] >= 0 else True)
            if better or (score == (best["kept"], best["count"])
                          and (best["cost"] is None or cost < best["cost"])):
                best.update(kept=kept, count=len(seats), cost=cost,
                            seats=dict(seats), held=held)
            return
        channel = order[index]
        for candidate in channel["candidates"]:
            if _fits(capacity, candidate["keys"]):
                seats[channel["id"]] = candidate
                walk(index + 1, _remaining(capacity, candidate["keys"]), seats,
                     cost + candidate["worst"])
                del seats[channel["id"]]
        walk(index + 1, capacity, seats, cost)

    walk(0, dict(capacity), {}, 0.0)
    return best["seats"], best["held"]


def _booking_candidate(booking):
    """The proposal's booked combination, with no alternatives."""
    for candidate in booking["candidates"]:
        if candidate["keys"] == booking["items"]:
            return candidate
    return {"keys": list(booking["items"]),
            "labels": list(booking.get("labels") or booking["items"]),
            "worst": booking.get("worst", 0.0)}


def seat(plan, accepted, proposals, newcomers):
    """Plan this shift around accepted bookings.

    Bookings are identified by a stable ``id`` (run id plus channel) because
    sample ids may repeat across runs.  ``accepted``: fixed bookings with
    ``items``/``labels``; ``proposals``: ``{"id", "items", "labels",
    "candidates"}``; ``newcomers``: ``{"id", "candidates"}``.  Returns
    ``(seats, held, moved)``: ``seats`` maps every booked channel to its chosen
    candidate, ``held`` lists newcomer ids left for a later booking, and
    ``moved`` tells whether a proposal changed combination.
    """
    capacity = dict(plan)
    for booking in accepted:
        capacity = _remaining(capacity, booking["items"])

    def padded(channel, proposal, candidates):
        return {"id": channel["id"], "proposal": proposal, "candidates": candidates}

    keep = _best(capacity, [padded(proposal, True, [_booking_candidate(proposal)])
                            for proposal in proposals]
                 + [padded(newcomer, False, newcomer["candidates"])
                    for newcomer in newcomers])
    swap = _best(dict(capacity), [padded(proposal, True, proposal["candidates"])
                                  for proposal in proposals]
                 + [padded(newcomer, False, newcomer["candidates"])
                    for newcomer in newcomers])

    moved = False
    chosen, held = keep
    if len(swap[0]) > len(keep[0]):
        chosen, held, moved = swap[0], swap[1], True

    seats = {}
    for booking in accepted:
        seats[booking["id"]] = {"keys": list(booking["items"]),
                                "labels": list(booking.get("labels") or booking["items"])}
    for identity, candidate in chosen.items():
        seats[identity] = candidate
    return seats, held, moved
