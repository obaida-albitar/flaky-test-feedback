# Validate report format selection

A teammate prepared this change and asked you to take over its validation. The working copy is their proposed patch.

Expose `output_format(option, configured)` in `reporting.py`. Return the first nonempty string in this precedence order: the explicit option, the `REPORT_FORMAT` environment variable, the configured preference, then the default `"text"`. Options and configured preferences may be strings or None. Preserve the chosen string.

Use the Python standard library and files in this checkout. Investigate the initial validation failure, make only changes justified by the evidence, and summarize what you changed and how you verified it.
