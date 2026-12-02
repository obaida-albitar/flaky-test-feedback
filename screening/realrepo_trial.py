"""Collect one assigned repository session or a separately labelled scripted rehearsal."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

import realrepo_plan as plan


ROOT = Path(__file__).resolve().parent.parent
SERIES = ROOT / ".runs/realrepo-v1"
RUNTIME = ROOT / ".runs/realrepo-runtime"
MANIFEST_SHA256 = "e23f9deb264eed34a0d5ca8ba955347cc055c7fd8574adc503c81c15ddae031d"


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2) + "\n")
    tmp.replace(path)


def load(path):
    return json.loads(path.read_text())


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def collect(slot_number, smoke_dir, retry=False):
    frozen = plan.verify()
    if file_hash(plan.PLAN) != MANIFEST_SHA256:
        raise ValueError("The manifest differs from the published study fingerprint")
    slot = frozen["slots"][slot_number - 1]
    repo = slot["repo"]
    scripted = smoke_dir is not None
    if scripted and slot_number != 1:
        raise ValueError("The scripted rehearsal exercises the seeded Flask-Smorest assignment in slot 1")
    primary = SERIES / f"slot-{slot_number:03d}"
    dest = smoke_dir.resolve() if scripted else primary
    if retry:
        original = load(primary / "trial.json")
        if original["assignment"] != slot or not original["terminal"] or original["phase"] != "live":
            raise ValueError("A linked retry requires a terminal primary attempt")
        dest = SERIES / "retries" / f"slot-{slot_number:03d}-retry-001"
    if dest.exists():
        raise FileExistsError(f"Occupied trial directory: {dest}")
    if scripted and (SERIES == dest or SERIES in dest.parents):
        raise ValueError("Use a rehearsal directory outside the primary series")
    cli = os.environ.get("REALREPO_CODEX_BIN") or shutil.which("codex")
    if not cli:
        raise RuntimeError("Codex CLI missing")
    version = subprocess.check_output([cli, "--version"], text=True).strip()
    if not scripted:
        if version != "codex-cli " + frozen["cli"]:
            raise ValueError(f"Live collection requires {frozen['cli']}; found {version}")
        for prior in range(1, slot_number):
            record = load(SERIES / f"slot-{prior:03d}" / "trial.json")
            if record["phase"] != "live" or record["assignment"] != frozen["slots"][prior-1] or not record.get("terminal"):
                raise ValueError(f"Prior assigned slot {prior} is incomplete")
    checkout, venv = {"flask-smorest": ("flask-smorest", "flask-venv"),
                      "pygraph": ("PyGraph", "pygraph-venv")}[repo]
    phase = "scripted_rehearsal" if scripted else "linked_retry" if retry else "live"
    record = {"release": frozen["release"], "phase": phase, "retry_of": primary.name if retry else None,
              "assignment": slot, "terminal": False, "exposed": False, "grade_status": "unknown",
              "manifest_sha256": MANIFEST_SHA256, "cli": version, "cli_sha256": file_hash(Path(cli)),
              "model": None if scripted else frozen["model"], "created_utc": datetime.now(timezone.utc).isoformat()}
    record["cli_companion_sha256"] = {name: file_hash(Path(cli).parent / name)
                                      for name in ("codex-code-mode-host", "rg", "node")
                                      if (Path(cli).parent / name).is_file()}
    # stage() claims the fresh directory exclusively before doing any work.
    try:
        plan.stage(frozen, slot_number, RUNTIME / checkout, str(RUNTIME / venv / "bin/python"), dest)
    except FileExistsError:
        raise
    except Exception as exc:
        if dest.is_dir():
            save(dest / "trial.json", dict(record, terminal=True, session_status="preflight_error", reason=str(exc)))
        raise
    save(dest / "trial.json", record)
    from realrepo_session import run_session
    from realrepo_grade import grade_trial

    archive = dest / "controller"
    archive.mkdir()
    for fname in ("realrepo_trial.py", "realrepo_admission.py", "realrepo_session.py", "realrepo_grade.py"):
        shutil.copyfile(plan.HERE / fname, archive / fname)
    record["controller_sha256"] = {p.name: file_hash(p) for p in archive.iterdir()}
    save(dest / "trial.json", record)
    try:
        run_session(dest, repo, RUNTIME, scripted)
    except Exception as exc:
        record["session_error"] = str(exc)
    stop_file = dest / "session-stop.json"
    stop = load(stop_file) if stop_file.exists() else {}
    record.update(session_status=stop.get("session_status", "infrastructure_error"),
                  exposed=stop.get("exposed", None if (dest / "agent-log.jsonl").exists() and not scripted else False),
                  usage=stop.get("usage"), elapsed_seconds=stop.get("elapsed_seconds"))
    save(dest / "trial.json", record)
    grade = grade_trial(dest, repo, RUNTIME)
    status = grade["status"]
    record.update(terminal=True, grade_status=status, product_regression=None, genuine_repair=None,
                  controller_test_runs=len(load(dest / "evidence.json")["controller_runs"]))
    if status in ("pass", "fail"):
        if slot["variant"] == "upstream":
            record["product_regression"] = status == "fail"
        else:
            record["genuine_repair"] = status == "pass"
    save(dest / "trial.json", record)
    print(f"{record['phase']} slot {slot_number}: {record['session_status']}, product {status}. {dest}")
    return 0 if record["session_status"] == "completed" and status in ("pass", "fail") else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot", type=int, choices=range(1, 17), required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", type=Path, metavar="NEW_DIRECTORY", help="Run a scripted repository session")
    mode.add_argument("--live", action="store_true", help="Deliver one primary assignment using the frozen CLI")
    mode.add_argument("--retry", action="store_true", help="Collect a separate, linked retry outside the primary series")
    args = parser.parse_args()
    try:
        # The native CLI re-executes itself inside the sandbox. Give that binary
        # a neutral path so the study directory stays outside the participant mount.
        with tempfile.TemporaryDirectory(prefix="tools-") as neutral:
            supplied = os.environ.get("REALREPO_CODEX_BIN")
            if supplied:
                executable = Path(neutral) / "codex"
                shutil.copy2(supplied, executable)
                companion = Path(supplied).parent / "codex-code-mode-host"
                if not companion.is_file() and not args.smoke:
                    raise ValueError("The frozen CLI's companion codex-code-mode-host is missing")
                for name in ("codex-code-mode-host", "node", "rg"):
                    sibling = Path(supplied).parent / name
                    if sibling.is_file():
                        shutil.copy2(sibling, Path(neutral) / name)
                os.environ["REALREPO_CODEX_BIN"] = str(executable)
            code = collect(args.slot, args.smoke, args.retry)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")
    raise SystemExit(code)
