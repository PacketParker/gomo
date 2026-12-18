"""Grow-cycle tracking and reminders.

A cycle is a start date. Each one-off reminder is due on a set day of the cycle
and stays until it is marked done. Plant food is due FEED_EVERY_DAYS after the
cycle start or the last feed, and a tank cleaning one calendar month after the
cycle start or the last cleaning. The stage follows the day count.
"""

import calendar
import datetime as dt
import threading

from store import load_json, save_json

REMINDERS = {  # key: (day of the cycle, label)
    "thin": (14, "Thin the seedlings"),
    "roots": (21, "Check the roots"),
    "harvest": (35, "Harvest or trim"),
}
FEED = "feed"
FEED_LABEL = "Add plant food"
FIRST_FEED_LABEL = "Add plant food. 1/4 per gal. 4 gal."
LATER_FEED_LABEL = "Add plant food. 1/2 per gal. 1 tbsp H2O2 per gal. 5 gal."
FEED_EVERY_DAYS = 7
CLEAN = "clean"
CLEAN_LABEL = "Clean water tank"
STAGES = ((35, "Harvest"), (21, "Root check"), (14, "Thinning"), (0, "Germination"))


class Cycle:
    def __init__(self, path):
        self._path = path
        self._lock = threading.Lock()
        self._state = load_json(
            path, {"started": None, "done": [], "fed": None, "cleaned": None}
        )

    def start(self, started):
        """Start a new cycle and reset all reminders."""
        self._update(
            started=_past_date(started).isoformat(), done=[], fed=None, cleaned=None
        )

    def set_start(self, started):
        """Change the start date of the current cycle. Completed reminders stay done."""
        self._update(started=_past_date(started).isoformat())

    def mark_done(self, key):
        if key == FEED:
            self._update(fed=dt.date.today().isoformat())
        elif key == CLEAN:
            self._update(cleaned=dt.date.today().isoformat())
        elif key in REMINDERS:
            with self._lock:
                done = sorted({*self._state["done"], key})
            self._update(done=done)
        else:
            raise ValueError("Unknown reminder")

    def status(self, today=None):
        today = today or dt.date.today()
        with self._lock:
            state = dict(self._state)
        if not state["started"]:
            return {"started": None, "due": []}

        started = dt.date.fromisoformat(state["started"])
        day = (today - started).days
        last_fed = dt.date.fromisoformat(state["fed"] or state["started"])
        last_cleaned = dt.date.fromisoformat(state["cleaned"] or state["started"])
        feed_label = LATER_FEED_LABEL if state["fed"] else FIRST_FEED_LABEL
        repeating = (  # key, date due, label when due, label before
            (FEED, last_fed + dt.timedelta(FEED_EVERY_DAYS), feed_label, FEED_LABEL),
            (CLEAN, _a_month_after(last_cleaned), CLEAN_LABEL, CLEAN_LABEL),
        )

        due, upcoming = [], []  # upcoming: (days until, label)
        for key, (on_day, label) in REMINDERS.items():
            if key in state["done"]:
                continue
            if day >= on_day:
                due.append((key, label))
            else:
                upcoming.append((on_day - day, label))
        for key, due_on, due_label, label in repeating:
            if today >= due_on:
                due.append((key, due_label))
            else:
                upcoming.append(((due_on - today).days, label))

        soonest = min(upcoming, default=None)
        return {
            "started": state["started"],
            "day": day,
            "stage": next(label for on_day, label in STAGES if day >= on_day),
            "due": [{"key": key, "label": label} for key, label in due],
            "next": (
                f"{soonest[1]} in {soonest[0]} day{'s' * (soonest[0] != 1)}"
                if soonest
                else None
            ),
        }

    def _update(self, **changes):
        with self._lock:
            self._state.update(changes)
            save_json(self._path, self._state)


def _a_month_after(date):
    """The same day of the next month, or that month's last day if it is shorter."""
    year, month = (
        (date.year + 1, 1) if date.month == 12 else (date.year, date.month + 1)
    )
    return dt.date(year, month, min(date.day, calendar.monthrange(year, month)[1]))


def _past_date(value):
    try:
        date = dt.date.fromisoformat(value or "")
    except ValueError:
        raise ValueError("Pick a start date") from None
    if date > dt.date.today():
        raise ValueError("The start date can't be in the future")
    return date
