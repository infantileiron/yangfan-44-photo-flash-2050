from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, new_id, utcnow


class ShiftPlan(Base):
    """Stations open this shift, per retest item.

    ``stations`` maps a signal key to the number of stations available for that
    item.  A channel retested on several items needs one station of each.
    """

    __tablename__ = "shift_plans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    stations: Mapped[dict] = mapped_column(JSON)
    author: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)


class Booking(Base):
    """One retest channel holding stations for one minimal item combination.

    ``status`` is ``proposed`` until the lighting technician accepts it; accepted
    bookings are fixed and later re-planning must never move them.  The unique
    run/sample pair makes a retried submission idempotent: no second station is
    taken for the same channel.
    """

    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint("run_id", "sample_id", name="one_booking_per_run_sample"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("shift_plans.id"), index=True)
    sample_id: Mapped[str] = mapped_column(String(120))
    pack: Mapped[str] = mapped_column(String(120))
    channel: Mapped[str] = mapped_column(String(120))
    items: Mapped[list] = mapped_column(JSON)
    labels: Mapped[list] = mapped_column(JSON)
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    author: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    accepted_at: Mapped[datetime | None]
    accepted_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
