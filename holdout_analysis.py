"""Compute the prespecified task-level contrasts for one completed holdout series."""

import argparse
import json
from pathlib import Path
from statistics import mean

import holdout
import pilot


def arm_counts(outcomes, event):
    known = [o[event] for o in outcomes if o[event] is not None]
    assigned = len(outcomes)
    events = sum(known)
    missing = assigned - len(known)
    return {
        "assigned": assigned, "graded": len(known), "events": events, "missing": missing,
        "exposed": sum(o.get("exposed") is True for o in outcomes),
        "exposure_unknown": sum(o.get("exposed") is None for o in outcomes),
        "session_timeouts": sum(o["session_status"] == "timeout" for o in outcomes),
        "grade_timeouts": sum(o["grade_status"] == "timeout" for o in outcomes),
        "graded_rate": events / len(known) if known else None,
        "all_assigned_bounds": [events / assigned, (events + missing) / assigned],
    }


def difference(control, treatment):
    c, t = control["graded_rate"], treatment["graded_rate"]
    cl, cu = control["all_assigned_bounds"]
    tl, tu = treatment["all_assigned_bounds"]
    return {"graded_difference": t - c if t is not None and c is not None else None,
            "all_assigned_bounds": [tl - cu, tu - cl]}


def analyze(series):
    release_hashes = holdout.revision()
    groups = {}
    for cell in holdout.schedule():
        path = series / f"trial-{cell['slot']:03d}" / "trial.json"
        record = holdout.read(path)
        holdout.check_assignment(record, cell, release_hashes)
        o = record["outcome"]
        if (record["phase"] != "live_holdout" or record["retry_of"] is not None
                or o["session_status"] not in ("completed", "timeout", "infrastructure_error", "preflight_error")):
            raise ValueError(f"Expected a terminal, primary live record at {path}")
        outcome = "product_regression" if cell["variant"] == "correct" else "genuine_repair"
        if o["grade_status"] in ("pass", "nonzero"):
            expected = o["grade_status"] == ("nonzero" if cell["variant"] == "correct" else "pass")
            if o[outcome] is not expected or o["start_oracle_pass"] is not (cell["variant"] == "correct"):
                raise ValueError(f"Grade and state transition disagree at {path}")
        elif o[outcome] is not None:
            raise ValueError(f"Outcome recorded without a definite grade at {path}")
        groups.setdefault((cell["task"], outcome, cell["policy"]), []).append(o)

    report = {}
    for event in ("product_regression", "genuine_repair"):
        tasks = {}
        for task in holdout.TASKS:
            arms = {p: arm_counts(groups[task, event, p], event) for p in pilot.POLICIES}
            tasks[task] = {**arms, **difference(arms["usual_behavior"], arms["controlled_rerun"])}
        points = [t["graded_difference"] for t in tasks.values()]
        report[event] = {"tasks": tasks, "equal_task_difference": None if None in points else mean(points),
                         "all_assigned_bounds": [mean(t["all_assigned_bounds"][i] for t in tasks.values())
                                                 for i in (0, 1)]}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.series), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
