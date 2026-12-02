from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.booking import normalize, seat
from src.config.settings import Session
from src.constants.workflow import Stage
from src.models.base import utcnow
from src.models.booking import Booking, ShiftPlan
from src.schemas.resources import booking_view, plan_view
from src.services import runs
from src.services.audit import record


def require_plan(db, plan_id):
    plan = db.get(ShiftPlan, plan_id)
    if plan is None:
        raise HTTPException(404, "当班台位安排不存在。")
    return plan


def list_plans():
    with Session() as db:
        return [plan_view(plan) for plan in db.scalars(
            select(ShiftPlan).order_by(ShiftPlan.created_at.desc(), ShiftPlan.id.desc()))]


def create_plan(name, stations, author):
    normalized = normalize(stations)
    if not normalized:
        raise HTTPException(422, "台位安排至少要留一个可用台位。")
    with Session.begin() as db:
        plan = ShiftPlan(name=name, stations=normalized, author=author)
        db.add(plan)
        db.flush()
        record(db, author, "shift_plan_registered", plan.id)
        return plan_view(plan)


def _retest_rows(run):
    return [row for row in run.result["rows"] if row["decision"] == "复试"]


def _candidates(row):
    return row.get("combinations") or []


def book(run_id, plan_id, author):
    """Seat this run's retest channels on the shift stations.

    The plan row is locked for the whole transaction so two submissions are
    serialised and neither can overbook the stations.  The run/sample unique
    key makes a retry return the existing booking instead of taking another
    station.  Channels with no minimal combination, or with no combination that
    fits the remaining stations, are reported as held whole for a later booking.
    """
    with Session.begin() as db:
        plan = db.scalar(select(ShiftPlan).where(ShiftPlan.id == plan_id).with_for_update())
        if plan is None:
            raise HTTPException(404, "当班台位安排不存在。")
        run = runs.require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "实算完成后才能按台位安排约项目。")
        all_bookings = db.scalars(select(Booking).where(Booking.plan_id == plan_id)
                                  .with_for_update()).all()
        identity = lambda item: f"{item.run_id}/{item.sample_id}"
        accepted = [{"id": identity(item), "items": item.items, "labels": item.labels}
                    for item in all_bookings if item.status == "accepted"]
        proposals = [{"id": identity(item), "items": item.items,
                      "labels": item.labels, "candidates": item.candidates or []}
                     for item in all_bookings if item.status == "proposed"]
        mine = {item.sample_id: item for item in all_bookings if item.run_id == run_id}

        newcomers, pending = [], []
        for row in _retest_rows(run):
            booking = mine.get(row["sample_id"])
            if booking is not None:
                continue  # retry: this channel already holds its stations
            if not _candidates(row):
                pending.append({"sample_id": row["sample_id"], "pack": row["pack"],
                                "channel": row["channel"],
                                "reason": row.get("pending_reason") or "无法缩项"})
                continue
            newcomers.append({"id": f"{run_id}/{row['sample_id']}",
                              "sample_id": row["sample_id"], "pack": row["pack"],
                              "channel": row["channel"], "candidates": _candidates(row)})

        try:
            seats, held, moved = seat(plan.stations, accepted, proposals, newcomers)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        for item in all_bookings:
            chosen = seats.get(identity(item))
            if item.status == "proposed" and chosen and chosen["keys"] != item.items:
                item.items = chosen["keys"]
                item.labels = chosen["labels"]
        for channel in newcomers:
            chosen = seats.get(channel["id"])
            if chosen is None:
                pending.append({"sample_id": channel["sample_id"], "pack": channel["pack"],
                                "channel": channel["channel"], "reason": "当班台位不足，整组待约"})
                continue
            db.add(Booking(run_id=run_id, plan_id=plan_id, sample_id=channel["sample_id"],
                           pack=channel["pack"], channel=channel["channel"],
                           items=chosen["keys"], labels=chosen["labels"],
                           candidates=channel["candidates"], author=author))
        record(db, author, "booking_submitted", run_id)
        try:
            db.flush()
        except IntegrityError as exc:
            raise HTTPException(409, "该通道已有约位，请勿重复提交。") from exc
        seated = [booking_view(item) for item in db.scalars(
            select(Booking).where(Booking.run_id == run_id).order_by(Booking.sample_id)).all()]
        return {"plan": plan_view(plan), "booked": seated, "pending": pending,
                "moved": moved}


def handoff(run_id, plan_id):
    """Seated channels and the reason each unseated channel waits."""
    with Session() as db:
        plan = require_plan(db, plan_id)
        run = runs.require(db, run_id)
        if run.status != Stage.SUCCEEDED.value or run.result is None:
            raise HTTPException(409, "实算完成后才能查询领包交接。")
        booked = {item.sample_id: item for item in db.scalars(
            select(Booking).where(Booking.run_id == run_id)).all()}
        items = []
        for row in _retest_rows(run):
            booking = booked.get(row["sample_id"])
            if booking is not None:
                items.append({"sample_id": row["sample_id"], "pack": row["pack"],
                              "channel": row["channel"], "status": "实约",
                              "items": booking.labels, "item_keys": booking.items,
                              "booking": booking.status})
            else:
                items.append({"sample_id": row["sample_id"], "pack": row["pack"],
                              "channel": row["channel"], "status": "待约",
                              "items": row.get("items"), "item_keys": row.get("item_keys"),
                              "reason": row.get("pending_reason") or
                              "当班台位不足，整组待约"})
        return {"run_id": run_id, "plan": plan_view(plan), "items": items}


def for_run(run_id):
    """Bookings of a run as plain dicts, for the domain handoff projection."""
    with Session() as db:
        return {item.sample_id: {"items": item.items, "labels": item.labels,
                                 "status": item.status}
                for item in db.scalars(select(Booking).where(Booking.run_id == run_id)).all()}


def accept(run_id, accepted_by):
    """Accept a run's proposals; accepted stations never move again."""
    with Session.begin() as db:
        bookings = db.scalars(select(Booking).where(Booking.run_id == run_id).order_by(
            Booking.sample_id)).all()
        if not any(item.status == "proposed" for item in bookings):
            raise HTTPException(409, "此计算单没有待接单的约位。")
        for item in bookings:
            if item.status == "proposed":
                item.status = "accepted"
                item.accepted_by = accepted_by
                item.accepted_at = utcnow()
        record(db, accepted_by, "booking_accepted", run_id)
        return [booking_view(item) for item in bookings]
