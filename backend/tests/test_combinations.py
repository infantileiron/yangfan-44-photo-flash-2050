import itertools
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.business.algorithm import analyze
from src.business.combinations import candidate_combinations, minimal_candidates, neighbor_donors
from src.business.demo import demo_rows
from src.business.diffusion import HealthyGraph
from src.business.recordings import SIGNALS, matrix, partition


def setup():
    rows = demo_rows()
    reference, calibration, pending = partition(rows)
    reference_values = matrix(reference)
    graph = HealthyGraph(reference_values)
    threshold = float(np.quantile(graph.score(matrix(calibration))[0], 0.95, method="higher"))
    healthy = graph.score(reference_values)[0] <= threshold
    return graph, threshold, healthy, pending


def test_demo_minimal_combinations_are_smallest():
    graph, threshold, healthy, pending = setup()
    expected = {"SA-P01": ["recycle", "drop", "output"],
                "SA-P02": ["drop", "output"],
                "SA-P04": ["pulse"]}
    for row in pending:
        if row["sample_id"] not in expected:
            continue  # healthy channels are not retested
        values = np.array([row[key] for key in SIGNALS], dtype=float)
        donors = neighbor_donors(graph, healthy, values)
        candidates = minimal_candidates(candidate_combinations(graph, values, donors, threshold))
        assert [expected[row["sample_id"]]] == [list(item["keys"]) for item in candidates]


def test_combination_holds_for_every_healthy_donor():
    graph, threshold, healthy, pending = setup()
    for row in pending:
        if row["sample_id"] == "SA-P03":
            continue
        values = np.array([row[key] for key in SIGNALS], dtype=float)
        donors = neighbor_donors(graph, healthy, values)
        chosen = minimal_candidates(candidate_combinations(graph, values, donors, threshold))[0]["keys"]
        for donor in donors:
            trial = values.copy()
            for position, key in enumerate(SIGNALS):
                if key in chosen:
                    trial[position] = graph.raw_reference[donor][position]
            assert float(graph.score(np.atleast_2d(trial))[0][0]) <= threshold


def test_no_combo_would_be_required_for_smallest_size():
    graph, threshold, healthy, pending = setup()
    for row in pending:
        if row["sample_id"] == "SA-P03":
            continue
        values = np.array([row[key] for key in SIGNALS], dtype=float)
        donors = neighbor_donors(graph, healthy, values)
        chosen = minimal_candidates(candidate_combinations(graph, values, donors, threshold))[0]
        smaller = len(chosen["keys"]) - 1
        assert not candidate_combinations(graph, values, donors, threshold) or smaller >= 0
        for size in range(1, len(chosen["keys"])):
            for combo in itertools.combinations(range(len(SIGNALS)), size):
                assert not all(
                    float(graph.score(np.atleast_2d([
                        graph.raw_reference[donor][position] if position in combo else values[position]
                        for position in range(len(SIGNALS))
                    ]))[0][0]) <= threshold
                    for donor in donors
                )


def test_analyze_attaches_items_and_pending_reasons():
    result = analyze(demo_rows(), 0.95)
    rows = {row["sample_id"]: row for row in result["rows"]}
    assert rows["SA-P01"]["items"] == ["回电时间", "瞬时压降", "相对光量"]
    assert rows["SA-P02"]["items"] == ["瞬时压降", "相对光量"]
    assert rows["SA-P04"]["items"] == ["脉宽"]
    assert rows["SA-P03"]["items"] is None
