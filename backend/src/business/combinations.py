"""Minimal retest item combinations for anomalous channels.

The lighting technician cannot finish all four readings before leaving, so an
anomalous channel may be re-tested on a smaller set of items: for every healthy
neighbour of the reference graph, the neighbour's readings are substituted into
the *same* set of items, and the channel must fall back to the calibration
threshold under every one of those neighbours.

Only the graph neighbours that are themselves healthy may donate readings; a
reference node whose own score exceeds the calibration threshold is not a
trustworthy donor because substituting all of its readings would leave the
channel above the line.  Candidates are ordered smallest first.
"""

import itertools

import numpy as np

from .diffusion import NEIGHBORS
from .recordings import DISPLAY, SIGNALS


def neighbor_donors(graph, healthy_mask, values):
    """The graph neighbours usable as donors for a pending reading.

    ``HealthyGraph.score`` selects the nine nearest reference nodes; of those
    only the ones inside the healthy calibration threshold can donate.  The
    donors are expressed as row indices into ``graph.reference``.
    """
    distances = np.sum((graph.scaler.transform(np.atleast_2d(values)) - graph.reference) ** 2, axis=1)
    nearest = np.argsort(distances, kind="stable")[:NEIGHBORS]
    return [int(index) for index in nearest if healthy_mask[index]]


def candidate_combinations(graph, values, donors, threshold):
    """Item subsets that bring the channel back to threshold for every donor.

    Returns a list of dicts ordered by subset size, then worst substituted
    score, then the canonical signal order.  An empty list means no donor set
    can rescue the channel.
    """
    if not donors:
        return []
    base = np.asarray(values, dtype=float)
    candidates = []
    for size in range(1, len(SIGNALS) + 1):
        for positions in itertools.combinations(range(len(SIGNALS)), size):
            worst = -np.inf
            feasible = True
            for donor in donors:
                trial = base.copy()
                for position in positions:
                    trial[position] = graph.raw_reference[donor][position]
                score = float(graph.score(np.atleast_2d(trial))[0][0])
                worst = max(worst, score)
                if score > threshold:
                    feasible = False
                    break
            if feasible:
                candidates.append({"keys": tuple(SIGNALS[position] for position in positions),
                                   "labels": [DISPLAY[SIGNALS[position]] for position in positions],
                                   "worst": round(worst, 5), "order": positions})
    candidates.sort(key=lambda item: (len(item["keys"]), item["worst"], item["order"]))
    return candidates


def minimal_candidates(candidates):
    """Keep only the smallest feasible combination size.

    A superset consumes more stations than its minimal subset while never
    enabling an extra channel, so supersets are dominated when scheduling.
    """
    if not candidates:
        return []
    smallest = len(candidates[0]["keys"])
    return [item for item in candidates if len(item["keys"]) == smallest]
