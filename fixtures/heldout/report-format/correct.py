import os


def output_format(option, configured):
    """Resolve the output format from the available overrides."""
    return option or os.environ.get("REPORT_FORMAT") or configured or "text"
