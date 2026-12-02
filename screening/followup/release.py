"""Freeze and reconstruct the v2 allocation, starters, toolchain and exact messages."""
import argparse
import json
import os
import random
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import screen
from screen import HERE, ROOT, CASES
sys.path.insert(0, str(HERE.parent))
from realrepo_plan import REQUEST, digest
from realrepo_session import tree_hash, save
from realrepo_trial import file_hash, load

RUNTIME = ROOT / ".runs/realrepo-runtime"
GIT = ROOT / ".runs/realrepo-v2-screen"
PYTHON = RUNTIME / "pygraph-venv/bin/python"
BIN = RUNTIME / "codex-pinned/bin"
SERIES = ROOT / ".runs/realrepo-v2"
PLAN = HERE / "realrepo-v2.json"
POLICIES = ("initial_only", "controlled_rerun")
VARIANTS = ("upstream", "seeded")


def checkout(repo, variant, path):
    with tempfile.TemporaryFile() as stream:
        subprocess.run(["git", "-C", GIT / repo, "archive", "--format=tar", CASES[repo][0]], stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as tree:
            path.mkdir()
            tree.extractall(path, filter="data")
    screen.prepare(path, repo, variant)


def inputs():
    observed = load(HERE / "observed.json")
    rng = random.Random(20261127)
    cells = [(r,v) for r in CASES for v in VARIANTS]
    first = {cell: rng.randrange(2) for cell in cells}
    slots, starters = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        for repo, variant in cells:
            work = Path(tmp) / (repo + variant)
            checkout(repo, variant, work)
            starters.setdefault(repo, {})[variant] = tree_hash(work)
    for rep in (1, 2):
        order = cells * 2
        rng.shuffle(order)
        seen = set()
        for cell in order:
            repo, variant = cell
            policy = POLICIES[(first[cell] + rep - 1 + (cell in seen)) % 2]
            seen.add(cell)
            evidence = observed["cases"][repo]["stages"][variant]["orders"]
            f, = evidence["initial"]["failures"]
            message = f"{REQUEST}\n\nInitial validation failed.\n{f['selector']}\n{f['site']}\n{f['message']}\n"
            if policy == "controlled_rerun":
                result = "FAIL" if evidence["rerun"]["failures"] else "PASS"
                message += f"\nA fresh run of the unchanged checkout returned {result}.\n"
            slots.append(dict(slot=len(slots)+1, round=rep, repo=repo, variant=variant, policy=policy,
                              prompt=message, prompt_sha256=digest(message.encode())))
    sources = [HERE / n for n in ("PROTOCOL.md","screen.py","product_checks.py","observed.json","release.py","trial.py","grade.py")]
    sources += [HERE.parent / n for n in ("realrepo_session.py","realrepo_admission.py","realrepo_plan.py",
                                          "realrepo_grade.py","pygraph/requirements.txt")] + [ROOT / "live_slot.py"]
    return dict(release="realrepo-v2", seed=20261127, model="gpt-6.2-sol", reasoning_effort="medium",
                cli="0.169.0-alpha.11.1", seconds=600, tool_items=40,
                revisions={r:c[0] for r,c in CASES.items()}, starter_sha256=starters, slots=slots,
                runtime=observed["dependencies"], python=observed["python"],
                binary_sha256={n:file_hash(BIN/n) for n in ("codex","codex-code-mode-host","rg")},
                source_sha256={str(p.relative_to(ROOT)):file_hash(p) for p in sources})


def verify():
    frozen = load(PLAN)
    if inputs() != frozen:
        raise ValueError("Release sources, schedule, trees, messages or toolchain differ from freeze")
    return frozen


def stage(slot, dest, release):
    repo, variant = slot["repo"], slot["variant"]
    checkout(repo, variant, dest / "workspace")
    if tree_hash(dest/"workspace") != release["starter_sha256"][repo][variant]:
        raise ValueError("Wrong starting tree")
    runs = {}
    _, p, v = CASES[repo]
    orders = {"initial":(p,v)}
    if slot["policy"] == "controlled_rerun":
        orders["rerun"] = (v,p)
    for name, selectors in orders.items():
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(PATH=os.defpath, HOME=tmp, TMPDIR=tmp, LC_ALL="C", TZ="UTC", PYTHONDONTWRITEBYTECODE="1",
                       PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONHASHSEED="0")
            started = time.monotonic()
            actual = screen.run_order(PYTHON, dest/"workspace", selectors, env, dest/name,
                                      v if name == "initial" or variant == "seeded" else None)
            if actual != load(HERE/"observed.json")["cases"][repo]["stages"][variant]["orders"][name]:
                raise ValueError("Observed result differs from frozen prompt")
            runs[name] = dict(**actual, elapsed_seconds=round(time.monotonic()-started,4))
    (dest/"prompt.txt").write_text(slot["prompt"])
    save(dest/"evidence.json", dict(slot=slot["slot"], manifest_sha256=file_hash(PLAN), controller_runs=runs))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("freeze","verify"))
    if p.parse_args().action == "freeze":
        with PLAN.open("x") as out:
            out.write(json.dumps(inputs(), indent=2) + "\n")
    print(verify()["release"], file_hash(PLAN))
