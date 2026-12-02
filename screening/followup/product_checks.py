"""Observe the two candidate products through their public APIs in a fresh process."""

import json
import os
import sys
from pathlib import Path


def markdown():
    from mdutils.mdutils import MdUtils
    from mdutils.fileutils import MarkDownFile

    observations = {}
    for filename in ("draft", "named.md", "existing.md"):
        destination = Path(filename if filename.endswith(".md") else filename + ".md")
        if filename == "existing.md":
            destination.write_text("obsolete")
        doc = MdUtils(filename)
        doc.new_paragraph("café")
        try:
            doc.create_md_file()
            observations[filename] = destination.read_text(encoding="utf-8")
        except FileNotFoundError:
            observations[filename] = "FileNotFoundError"
    file = MarkDownFile("notes.md")
    file.rewrite_all_file("a")
    file.append_end("b")
    observations["append"] = Path("notes.md").read_text()
    return observations


def config():
    from configbetter import Config

    observations = {}
    for explicit in (False, True):
        if explicit:
            os.environ["XDG_CACHE_HOME"] = "/configured/cache"
        for app in ("one", "two"):
            obj = Config(app)
            prefix = ("override" if explicit else "default") + "/" + app
            observations[prefix + "/cache"] = obj.cache
            observations[prefix + "/config"] = obj.config
    return observations


if __name__ == "__main__":
    repo, work = sys.argv[1:]
    sys.path.insert(0, work)
    print(json.dumps(markdown() if repo == "mdutils" else config()))
