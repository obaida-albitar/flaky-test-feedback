from datetime import datetime, timezone


def archive_day(timestamp):
    """Return the UTC calendar date used for archive partitioning."""
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).date().isoformat()
