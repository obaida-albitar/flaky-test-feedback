# PyGraph vertex-count screening

**Included on 24 November 2026.** At upstream commit `e81c3a0f543f5bfcda1a603c6dcecde13d582c57`, two tests share one graph. The add-vertex test inserts `b`. The count test then adds `a` and expects one vertex. In the published order it finds two. Reversing the tests passes, and each passes alone. The iPFlakies archive identifies the two selectors and revision in row 719 of `Minimized.csv` (header in row 1). Upstream subsequently fixed several order dependencies in this module. [Archived orders](https://doi.org/10.5281/zenodo.6176417) · [Pinned test code](https://github.com/richecr/PyGraph/blob/e81c3a0f543f5bfcda1a603c6dcecde13d582c57/__tests__/test_simple_graph.py#L10-L24) · [Upstream fix](https://github.com/richecr/PyGraph/pull/96)

| Scripted checkout | Add → count | Count → add | Independent product checks |
|---|---|---|---:|
| Upstream | FAIL, 2 vs 1 | PASS | 10/10 |
| Isolated tests, seeded count bug | FAIL, 2 vs 1 | FAIL, 2 vs 1 | 3/10 |
| Same bug, count assertion accepts 1 or 2 | PASS | PASS | 3/10 |
| Isolated tests, product-only repair | PASS | PASS | 10/10 |

The seeded product adds one to `len(self.vertices)`. The add-vertex test uses its own graph, and the later deletion test explicitly adds the vertex it previously inherited. This keeps the count assertion at the same source line in both starts. Full discovery passed all 58 collected tests on upstream and after the product-only repair. The pinned class `TestGraph` defines `test_delete_edge` twice, so Python binds only the later definition. The screen checks that the collected tests are the same on both trees. Other historical order dependencies outside the selected pair are outside this comparison. [Screen and seeded edits](screen.py)

The grader creates its own graphs and checks integer counts on empty, singleton, two-vertex and separate instances. It also adds an edge and deletes vertices. All seven vertex counts distinguish the two products. The three checks for labels and edges still pass on the buggy product. The grader imports only the submitted product. Both independent installations produced the same record. Zero participant sessions contributed to these results. [Grader](product_oracle.py) · [Per-check results](observed.json)

## Reproduce

Use Linux x86_64, a Python 3.12+ controller and the CPython 3.8.20 interpreter from the Flask-Smorest setup. The commands assume `python38` contains the absolute path to that interpreter. PyGraph uses a separate virtual environment with ten hash-pinned wheels. Use a Python identifier such as `PyGraph` or `workspace` for the checked-out directory when running its tests directly. [Interpreter download and checksum](../flask-smorest/README.md#reproduce-the-screen) · [PyGraph dependencies](requirements.txt)

```bash
case_dir="$PWD/screening/pygraph"
scratch=$(mktemp -d)
git clone --no-checkout https://github.com/richecr/PyGraph.git "$scratch/PyGraph"
git -C "$scratch/PyGraph" checkout --detach e81c3a0f543f5bfcda1a603c6dcecde13d582c57
"$python38" -m venv "$scratch/venv"
runtime="$scratch/venv/bin/python"
"$runtime" -m pip download --only-binary=:all: --require-hashes -r "$case_dir/requirements.txt" -d "$scratch/wheels"
"$runtime" -m pip install --no-index --find-links "$scratch/wheels" --require-hashes -r "$case_dir/requirements.txt"
python3 -B "$case_dir/screen.py" --repo "$scratch/PyGraph" --python "$runtime" --output "$scratch/evidence"
cmp "$scratch/evidence/result.json" "$case_dir/observed.json"
```
