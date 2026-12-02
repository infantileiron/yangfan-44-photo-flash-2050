import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.business.booking import normalize, seat


def cand(keys, worst=1.0):
    return {"keys": keys, "labels": list(keys), "worst": worst}


def test_accepted_never_moves():
    plan = {"drop": 1, "output": 1}
    accepted = [{"id": "A", "items": ["drop"], "labels": ["drop"]}]
    seats, held, moved = seat(plan, accepted, [], [{"id": "N", "candidates": [cand(["drop", "output"])]}])
    assert seats["A"]["keys"] == ["drop"]
    assert held == ["N"]  # no stations can hold both items with drop taken


def test_replan_seats_more_by_switching_combination():
    plan = {"recycle": 1, "drop": 1, "output": 1, "pulse": 1}
    proposals = [{"id": "Q", "items": ["drop", "output"], "labels": ["drop", "output"],
                  "candidates": [cand(["drop", "output"]), cand(["pulse"], 2.0)]}]
    newcomers = [{"id": "N", "candidates": [cand(["recycle", "drop", "output"])]}]
    seats, held, moved = seat(plan, [], proposals, newcomers)
    assert moved is True
    assert seats["Q"]["keys"] == ["pulse"]
    assert "N" in seats and not held


def test_equal_count_keeps_incumbent_proposals():
    plan = {"drop": 2, "output": 2}
    proposals = [{"id": "Q1", "items": ["drop"], "labels": ["drop"], "candidates": [cand(["drop"])]},
                 {"id": "Q2", "items": ["drop"], "labels": ["drop"], "candidates": [cand(["drop"])]}]
    newcomers = [{"id": "N", "candidates": [cand(["drop", "output"])]}]
    seats, held, moved = seat(plan, [], proposals, newcomers)
    assert moved is False
    assert set(seats) == {"Q1", "Q2"}
    assert held == ["N"]


def test_whole_channel_held_when_no_combination_available():
    plan = {"recycle": 1}
    seats, held, moved = seat(plan, [], [], [{"id": "N", "candidates": [cand(["drop", "output"])]}])
    assert seats == {} and held == ["N"] and moved is False


def test_normalize_drops_zero_and_negative_stations():
    assert normalize({"recycle": 2, "drop": 0, "output": -1}) == {"recycle": 2}
