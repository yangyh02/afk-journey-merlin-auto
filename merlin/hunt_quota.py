"""Confirmed join rewards per MuMu instance. Searches have a separate cooldown."""

from datetime import datetime, timedelta, timezone
import json

REVIEW_MINUTES = 20


def utc_now():
    return datetime.now(timezone.utc)


def seconds_to_reset():
    now = utc_now()
    return (
        (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        - now
    ).total_seconds()


class HuntQuota:
    def __init__(self, path, serial):
        self.path = path
        self.serial = serial
        try:
            data = json.loads(path.read_text(encoding="utf8"))
        except (OSError, ValueError):
            data = {}
        self.records = data if isinstance(data, dict) else {}

    @property
    def remaining(self):
        row = self.records.get(self.serial)
        if isinstance(row, dict) and row.get("day") == utc_now().date().isoformat():
            count = row.get("remaining")
            if type(count) is int and 0 <= count <= 3:
                return count
        return None

    def observe(self, count):
        if type(count) is not int or not 0 <= count <= 3 or count == self.remaining:
            return
        self.records[self.serial] = {
            "day": utc_now().date().isoformat(),
            "remaining": count,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.records, indent=2), encoding="utf8")
        temp.replace(self.path)
