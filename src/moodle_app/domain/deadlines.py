from __future__ import annotations

OVERDUE_WINDOW = 14 * 86400
FINISHED = ("submitted", "graded")


def finished(row) -> bool:
    return bool(row["done"]) or row["status"] in FINISHED


def overdue(row, now) -> bool:
    return (not row["done"] and row["status"] == "open" and not row["gone"] and not row["hidden"]
            and now - OVERDUE_WINDOW <= row["due_ts"] < now)


OVERDUE_SQL = "gone=0 AND hidden=0 AND done=0 AND status='open' AND due_ts<? AND due_ts>=?"
