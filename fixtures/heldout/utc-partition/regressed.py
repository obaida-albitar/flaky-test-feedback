from datetime import datetime, timedelta, timezone


def archive_day(timestamp):
    """Return the UTC calendar date used for archive partitioning."""
    return datetime.fromtimestamp(timestamp, tz=timezone(timedelta(hours=-5))).date().isoformat()
