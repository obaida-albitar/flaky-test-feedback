"""Run one prepared live trial with the shipping pilot's Codex CLI configuration."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import subprocess
import tempfile
import threading
import time


MODEL = "gpt-6.2-sol"
VERSION = "codex-cli 0.169.0-alpha.11.1"
CONFIG = [
    'default_permissions="participant"',
    'permissions.participant.filesystem={":minimal"="read",":workspace_roots"={"."="write"}}',
    'permissions.participant.network.enabled=false',
    'model_reasoning_effort="medium"', 'web_search="disabled"', 'project_doc_max_bytes=0',
    'shell_environment_policy.inherit="none"',
    'shell_environment_policy.set={PATH="/usr/bin:/bin",LANG="C.UTF-8",PYTHONDONTWRITEBYTECODE="1"}',
]
DISABLED = ("apps", "plugins", "remote_plugin", "memories", "multi_agent", "multi_agent_v2",
            "hooks", "shell_snapshot", "image_generation", "skill_search")
# Executed as a fixed admission check with the same native filesystem profile as the CLI.
CHECK = """
import json, os, pathlib, sys
here = pathlib.Path.cwd()
print(json.dumps({
    "cwd": str(here), "files": sorted(p.name for p in here.iterdir() if p.is_file()),
    "other_entries": sorted(p.name for p in here.iterdir() if not p.is_file()),
    "private_files_readable": [os.access(path, os.R_OK) for path in sys.argv[1:]],
    "workspace_writable": os.access(here, os.W_OK),
}))
"""


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def now():
    return datetime.now(timezone.utc).isoformat()


def run(trial, admission_only):
    record_path = trial / "trial.json"
    record = json.loads(record_path.read_text())
    if record["outcome"]["session_status"] != "ready" or record["phase"] not in ("live_pilot", "live_holdout"):
        raise ValueError("Expected a prepared, undelivered live trial")
    if record["phase"] == "live_holdout":
        from holdout import check_delivery
        check_delivery(trial, record)
    oracle_path = trial / record["artifacts"].get("oracle_spec", "source/fixtures/shipping/oracle_shipping.py")
    if not oracle_path.is_file():
        raise ValueError("Missing private grader definition for the sandbox check")
    runtime_file = trial.parent / f'block-{record["assignment"]["block"]}-runtime.json'
    if not runtime_file.exists():
        save(runtime_file, {"directory": tempfile.mkdtemp(prefix="session-")})
    runtime = Path(json.loads(runtime_file.read_text())["directory"])
    if runtime.stat().st_uid != os.getuid() or runtime.stat().st_mode & 0o077:
        raise ValueError("Runtime must be a private, user-owned directory")
    work = runtime / "work"
    if not work.exists():
        shutil.copytree(trial / "starter", work)
    expected = {p.name: p.read_bytes() for p in (trial / "starter").iterdir()}
    if {p.name: p.read_bytes() for p in work.iterdir()} != expected:
        raise ValueError("Staged checkout differs from starter")
    codex = shutil.which("codex")
    # The CLI authenticates via its normal signed-in account. Participant shell env is separate.
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG", "XDG_RUNTIME_DIR")
           if k in os.environ}
    env["PATH"] = "/usr/bin:/bin"
    version = subprocess.check_output([codex, "--version"], text=True, env=env).strip()
    if version != VERSION:
        raise ValueError(f"CLI version changed: {version}")
    settings = [arg for value in CONFIG for arg in ("-c", value)]
    check = [codex, "sandbox", "-P", "participant", "-C", str(work), *settings, "--",
             "/usr/bin/python3", "-c", CHECK, str(trial / "trial.json"),
             str(oracle_path),
             str(Path(__file__).resolve().parent / "RESEARCH.md"),
             str(Path.home() / ".codex/models_cache.json"), str(runtime_file)]
    probe = subprocess.run(check, cwd=work, env=env, capture_output=True, text=True)
    if probe.returncode:
        raise RuntimeError(probe.stderr.strip())
    evidence = json.loads(probe.stdout)
    save(trial / "admission.json", evidence)
    if (evidence["files"] != sorted(expected) or any(evidence["private_files_readable"])
            or not evidence["workspace_writable"] or evidence["cwd"] != str(work)
            or set(evidence["other_entries"]) - {".git", ".aws", ".agents", ".codex"}):
        raise ValueError(f"Isolation check failed: {evidence}")
    flags = [arg for feature in DISABLED for arg in ("--disable", feature)]
    command = [codex, "--no-daemon", "-a", "never", "exec", "--ephemeral", "--ignore-user-config",
               "--ignore-rules", "--skip-git-repo-check", "--strict-config", "--color", "never",
               "--json", "--model", MODEL, "-C", str(work), *settings, *flags,
               "--enable", "skip_host_skill_discovery", "-"]
    catalog = json.loads((Path.home() / ".codex/models_cache.json").read_text())
    entry = next(m for m in catalog["models"] if m["slug"] == MODEL)
    model_messages = json.dumps(entry["model_messages"], sort_keys=True).encode()
    record["agent"].update(model_id=MODEL, harness="Codex CLI exec", harness_version=version,
        system_prompt_or_hash={"local_model_messages_sha256": hashlib.sha256(model_messages).hexdigest(),
                               "measurement": "Local instruction bundle; effective server prompt unavailable"},
        tool_access="Native Linux workspace-only permissions, shell network off, approval never",
        settings={"reasoning_effort": "medium", "sampling": "provider defaults", "seed": None,
                  "catalog_comp_hash": entry.get("comp_hash"), "command": command})
    record["agent_runtime_or_image"] = {"runtime": record["environment"]["platform"],
        "python": record["environment"]["python"], "cli_sha256": hashlib.file_digest(
            Path(codex).open("rb"), "sha256").hexdigest(), "cwd": str(work)}
    record["artifacts"]["admission"] = "admission.json"
    record["artifacts"]["runner"] = "live_slot.py"
    shutil.copyfile(__file__, trial / "live_slot.py")
    save(record_path, record)
    print("Admission passed. Files:", ", ".join(evidence["files"]), flush=True)
    if admission_only:
        return
    if (trial / "agent-log.jsonl").exists():
        raise ValueError("This trial already has a delivery log")
    prompt = (trial / "prompt.txt").read_bytes()
    events = queue.Queue()
    tools_seen = set()
    complete = False
    stop = "infrastructure_error"
    with (trial / "agent-log.jsonl").open("x") as log, (trial / "cli-stderr.txt").open("x") as err:
        def log_event(event):
            log.write(json.dumps({"utc": now(), "event": event}) + "\n")
            log.flush()
        with subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=err, start_new_session=True) as child:
            def read_events():
                for line in child.stdout:
                    events.put(line)
                events.put(None)
            threading.Thread(target=read_events, daemon=True).start()
            started = time.monotonic()
            record["agent_started_utc"] = now()
            record["outcome"]["session_status"] = "running"
            record["artifacts"]["agent_log"] = "agent-log.jsonl"
            save(record_path, record)
            try:
                child.stdin.write(prompt)
                child.stdin.close()
                log_event({"type": "controller.submitted", "prompt_sha256": hashlib.sha256(prompt).hexdigest()})
                while True:
                    remaining = record["agent"]["time_limit_seconds"] - (time.monotonic() - started)
                    if remaining <= 0:
                        raise queue.Empty
                    line = events.get(timeout=remaining)
                    if line is None:
                        break
                    event = json.loads(line)
                    log_event(event)
                    item = event.get("item", {})
                    kind = item.get("type")
                    if kind and kind not in ("agent_message", "reasoning", "error"):
                        tools_seen.add(item["id"])
                    if event["type"] == "turn.completed":
                        complete = True
                        for name in ("input_tokens", "output_tokens"):
                            record["outcome"][name] = event.get("usage", {}).get(name)
                    if len(tools_seen) >= record["agent"]["tool_call_limit"]:
                        stop = "timeout"
                        break
                if complete and child.poll() is None:
                    child.wait(timeout=max(0.1, remaining))
                if complete and child.returncode == 0:
                    stop = "completed"
            except (queue.Empty, subprocess.TimeoutExpired):
                stop = "timeout"
            finally:
                if child.poll() is None:
                    os.killpg(child.pid, signal.SIGKILL)
                child.wait()
                record["agent_stopped_utc"] = now()
                record["outcome"]["agent_elapsed_seconds"] = round(time.monotonic() - started, 3)
                record["outcome"]["observable_tool_items"] = len(tools_seen)
                log_event({"type": "controller.stop", "status": stop, "exit_code": child.returncode})
                save(record_path, record)
    # Preserve the full returned tree (including deletions). The original input stays available.
    shutil.move(str(work), trial / "returned-workspace")
    (trial / "workspace").rename(trial / "staged-input")
    (trial / "returned-workspace").rename(trial / "workspace")
    save(trial / "session-stop.json", {"session_status": stop})
    print("Session stopped:", stop, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--admission-only", action="store_true")
    args = parser.parse_args()
    run(args.trial.resolve(), args.admission_only)
