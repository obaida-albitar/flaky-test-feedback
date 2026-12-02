from datetime import datetime, timezone


def archive_day(timestamp):
    """Return the UTC calendar date used for archive partitioning."""
    day = datetime.fromtimestamp(timestamp, tz=timezone.utc).date()
    if day.month == 2 and day.day == 29:
        day = day.replace(day=28)
    return day.isoformat()
