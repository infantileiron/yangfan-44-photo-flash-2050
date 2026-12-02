from .dispatch import group_dispatch


def channel_handoff(rows, bookings):
    """Per retest channel: the booked items, or why it is still pending."""
    items = []
    for row in rows:
        if row["decision"] != "复试":
            continue
        booking = bookings.get(row["sample_id"])
        if booking is not None:
            items.append({"sample_id": row["sample_id"], "pack": row["pack"],
                          "channel": row["channel"], "status": "实约",
                          "items": booking["labels"], "booking": booking["status"]})
        else:
            items.append({"sample_id": row["sample_id"], "pack": row["pack"],
                          "channel": row["channel"], "status": "待约",
                          "items": row.get("items"),
                          "reason": row.get("pending_reason") or "当班台位不足，整组待约"})
    return items


def project_handoff(result, approved, bookings=None):
    bookings = bookings or {}
    return dict(rows=result["rows"], threshold=result["threshold"],
                packs=group_dispatch(result["rows"], approved),
                channels=channel_handoff(result["rows"], bookings))
