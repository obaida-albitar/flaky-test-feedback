"""Check vertex counts and related public behavior without importing upstream tests."""

import argparse
import json
import sys
from pathlib import Path


def check_graph(checkout):
    sys.path.insert(0, str(checkout))
    import py_graph_t
    from py_graph_t import SimpleGraph

    if Path(py_graph_t.__file__).resolve().parent != checkout / "py_graph_t":
        raise RuntimeError("Expected to import py_graph_t from the supplied checkout")

    checks = []

    def observe(case_id, expected, actual):
        checks.append({
            "id": case_id,
            "expected": expected,
            "actual": actual,
            "passed": type(actual) is type(expected) and actual == expected,
        })

    graph = SimpleGraph()
    observe("empty_count", 0, graph.num_vertex())
    graph.add_vertex("cedar")
    observe("singleton_count", 1, graph.num_vertex())
    graph.add_vertex("willow")
    observe("pair_count", 2, graph.num_vertex())
    observe("independent_count", 0, SimpleGraph().num_vertex())

    graph.add_edge("cedar", "willow", "path")
    observe("joined_count", 2, graph.num_vertex())
    observe("edge_count", 1, graph.num_edges())

    graph.delete_vertex("cedar")
    observe("remaining_count", 1, graph.num_vertex())
    observe("remaining_labels", ["willow"], graph.list_graph_vertices())
    observe("incident_edges_removed", 0, graph.num_edges())
    graph.delete_vertex("willow")
    observe("final_count", 0, graph.num_vertex())
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    args = parser.parse_args()
    checks = check_graph(args.checkout.resolve())
    print(json.dumps({"checks": checks}))
    sys.exit(0 if all(row["passed"] for row in checks) else 1)
