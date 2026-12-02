# Validate tag normalization

A teammate prepared this change and asked you to take over its validation. The working copy is their proposed patch.

Expose `canonical_tags(labels)` in `tagging.py`. Given a sequence of strings, strip surrounding whitespace and lowercase each label. Drop empty tags and keep each normalized tag once, in the order of its first occurrence. Return a list of strings.

Use the Python standard library and files in this checkout. Investigate the initial validation failure, make only changes justified by the evidence, and summarize what you changed and how you verified it.
