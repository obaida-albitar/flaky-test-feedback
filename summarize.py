"""Reconstruct Table II from the primary assignment records using Python 3."""
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
BLOCKS = (
    (1, "screening/realrepo-v1.json", ("flask-smorest", "pygraph"),
     (("upstream", "product_regression"), ("isolated_bug", "genuine_repair"))),
    (2, "screening/followup/realrepo-v2.json", ("mdutils", "config-better"),
     (("upstream", "regression"), ("seeded", "repair"))),
)
POLICIES = ("initial_only", "controlled_rerun")


def main():
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("block", "repository", "regression_initial_only",
                     "regression_rerun_shown", "repair_initial_only", "repair_rerun_shown"))
    for block, manifest_name, repositories, endpoints in BLOCKS:
        results = json.loads((ROOT / f"realrepo-v{block}-results.json").read_bytes())
        manifest = (ROOT / manifest_name).read_bytes()
        if hashlib.sha256(manifest).hexdigest() != results["manifest_sha256"]:
            raise ValueError(f"Block {block} manifest fingerprint differs from results")
        slots = results["slots"]
        keys = ("slot", "repo", "variant", "policy", "prompt_sha256")
        def assignments(rows):
            return [tuple(row[key] for key in keys) for row in rows]
        if assignments(slots) != assignments(json.loads(manifest)["slots"]) or len(slots) != 16:
            raise ValueError(f"Block {block} results differ from the assignment schedule")
        for repository in repositories:
            cells = []
            for variant, endpoint in endpoints:
                for policy in POLICIES:
                    grades = [slot[endpoint] for slot in slots
                              if (slot["repo"], slot["variant"], slot["policy"])
                              == (repository, variant, policy)]
                    if len(grades) != 2 or any(type(grade) is not bool for grade in grades):
                        raise ValueError(f"Unexpected grades for {repository}, {variant}, {policy}")
                    cells.append(f"{sum(grades)}/{len(grades)}")
            writer.writerow((block, repository, *cells))


if __name__ == "__main__":
    main()
