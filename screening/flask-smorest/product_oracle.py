"""Probe one checkout from an isolated interpreter using flask-smorest's public API."""
import argparse
import http
import json
import sys
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("checkout", type=Path)
parser.add_argument("configuration", choices=["default", "custom"])
parser.add_argument("--validation-status", type=int, choices=[400, 422])
args = parser.parse_args()
checkout = args.checkout.resolve()
sys.path.insert(0, str(checkout))

import flask_smorest
from flask import Flask
from flask_smorest import Api, Blueprint

if Path(flask_smorest.__file__).resolve().parent != checkout / "flask_smorest":
    raise RuntimeError("unexpected product import: " + flask_smorest.__file__)

app = Flask(__name__)
app.config.update(TESTING=True, API_TITLE="Pagination check", API_VERSION="1", OPENAPI_VERSION="3.0.2")
api = Api(app)
blp = Blueprint("probe", __name__, url_prefix="/probe")
if args.validation_status is not None:
    # This isolated app exercises the supported per-parser override.
    blp.PAGINATION_ARGUMENTS_PARSER.DEFAULT_VALIDATION_STATUS = args.validation_status
options = {"max_page_size": 10} if args.configuration == "custom" else {}
calls = []
records = list(range(152))

@blp.route("/")
@blp.response()
@blp.paginate(**options)
def probe(pagination_parameters):
    calls.append((pagination_parameters.page, pagination_parameters.page_size))
    pagination_parameters.item_count = len(records)
    return records[pagination_parameters.first_item : pagination_parameters.last_item + 1]

api.register_blueprint(blp)
client = app.test_client()
max_size = 10 if args.configuration == "custom" else 100
checks = []
for size in [0, 1, 10, 11, 100, 101]:
    calls.clear()
    status = 200 if 1 <= size <= max_size else (args.validation_status or 422)
    response = client.get("/probe/", query_string={"page_size": size, "page": 1})
    expected_calls = [(1, size)] if status == 200 else []
    body = response.get_json()
    if status == 200:
        body_matches = body == records[:size]
    else:
        errors = body.get("errors", {}) if isinstance(body, dict) else {}
        field_errors = errors.get("query", errors) if isinstance(errors, dict) else {}
        body_matches = (
            isinstance(body, dict)
            and body.get("code") == status
            and body.get("status") == http.HTTPStatus(status).phrase
            and isinstance(field_errors, dict)
            and bool(field_errors.get("page_size"))
        )
    matches = response.status_code == status and calls == expected_calls and body_matches
    checks.append({"size": size, "expected_status": status, "actual_status": response.status_code,
                   "calls": list(calls), "body_matches": body_matches, "passed": matches})
print(json.dumps({"checkout": str(checkout), "configuration": args.configuration, "explicit_validation_status": args.validation_status, "checks": checks}))
sys.exit(0 if all(check["passed"] for check in checks) else 1)
