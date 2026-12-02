import os


def output_format(option, configured):
    """Resolve the output format from the available overrides."""
    return os.environ.get("REPORT_FORMAT") or option or configured or "text"
