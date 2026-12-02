def canonical_tags(labels):
    """Normalize labels and keep the first occurrence of each tag."""
    tags = []
    for label in labels:
        tag = label.strip().lower()
        if tag and tag not in tags:
            tags.append(tag)
    return sorted(tags)
