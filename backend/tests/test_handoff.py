import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.business.handoff import channel_handoff, project_handoff
from src.business.algorithm import analyze
from src.business.demo import demo_rows


def test_channel_handoff_marks_booked_and_pending():
    result = analyze(demo_rows(), 0.95)
    bookings = {"SA-P01": {"items": ["recycle", "drop", "output"],
                           "labels": ["回电时间", "瞬时压降", "相对光量"],
                           "status": "accepted"}}
    channels = channel_handoff(result["rows"], bookings)
    by_id = {row["sample_id"]: row for row in channels}
    assert set(by_id) == {"SA-P01", "SA-P02", "SA-P04"}
    assert by_id["SA-P01"]["status"] == "实约"
    assert by_id["SA-P01"]["items"] == ["回电时间", "瞬时压降", "相对光量"]
    assert by_id["SA-P02"]["status"] == "待约"
    assert "整组待约" in by_id["SA-P02"]["reason"]


def test_packs_still_group_by_package():
    result = analyze(demo_rows(), 0.95)
    handoff = project_handoff(result, {"SA-P01", "SA-P02"}, {})
    assert handoff["packs"]["A-37"]["dispatch"] == "整包留仓"
    assert handoff["packs"]["A-42"]["dispatch"] == "单路复试"
