"""
app.py  --  Member 3: Flask backend & integration
=================================================

Loads the dataset once at startup, then serves:

    GET  /api/health              process + dataset status
    GET  /api/dataset/stats       preprocessing stats (filters, frequencies)
    GET  /api/dataset/preview     first n raw CSV rows
    GET  /api/mine                mine with query params
    POST /api/mine                mine with JSON body

Thresholds are fractions (0.05) or percent strings ("5%").

Deployment (all optional environment variables)
    FLASK_DEBUG=1       Werkzeug debugger and reloader. Never enable in production.
    PORT                port for `python app.py` (default 5000)
    CORS_ORIGINS        comma-separated origins allowed to call /api from another
                        site; "*" allows all. Not needed when Flask serves the
                        frontend itself (same origin).
    FRONTEND_DIST       folder with the built frontend (default ../frontend/dist).
                        If it contains index.html, Flask serves it at "/".

Production:  gunicorn --chdir backend "app:create_app()"
"""

from __future__ import annotations
import math
import os
from functools import lru_cache
from typing import Any

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import NotFound
from werkzeug.utils import safe_join

from apriori import AprioriError, run_apriori
from preprocessing import PreprocessingError, get_dataset_preview, load_and_preprocess

DATASET_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "data", "indian_roads_dataset.csv")

DEFAULT_FRONTEND_DIST = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "dist"
)

#: Origins allowed to call the API from a browser when none are configured:
#: the Vite dev server. (Same-origin requests never need CORS.)
DEFAULT_CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]

SEVERITY_ATTRIBUTE = "accident_severity"


class ApiError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _error_payload(message: str, status_code: int):
    return jsonify({"error": message, "status": status_code}), status_code


MIN_SUPPORT_FLOOR = 0.01
DEFAULT_MAX_K = 4
MAX_RULES_RETURNED = 500


def _parse_threshold(value: Any, name: str, min_floor: float = 0.0) -> float:
    """
    Return a fraction in (0, 1].

    A bare number is always a fraction (0.05 = 5%, 1 = 100%). A percentage must
    be written as a string with a percent sign ("5%"). Bare numbers above 1 are
    rejected rather than guessed at, because 1 would otherwise be ambiguous
    (1% or 100%?).
    """
    if value is None or value == "":
        raise ApiError(f"{name} is required.")
    if isinstance(value, bool):
        raise ApiError(f"{name} must be a number.")
    is_percent = False
    if isinstance(value, str):
        text = value.strip()
        is_percent = text.endswith("%")
        try:
            value = float(text.rstrip("%").strip())
        except ValueError as exc:
            raise ApiError(f"{name} must be a number.") from exc
    elif not isinstance(value, (int, float)):
        raise ApiError(f"{name} must be a number.")
    value = float(value)
    if not math.isfinite(value):
        raise ApiError(f"{name} must be a finite number.")
    if is_percent:
        if value <= 0 or value > 100:
            raise ApiError(f"{name} must be between 0% and 100%.")
        value /= 100.0
    elif value <= 0 or value > 1:
        raise ApiError(
            f"{name} must be a fraction > 0 and <= 1 (e.g. 0.05), "
            f"or a percentage string such as \"5%\" (got {value})."
        )
    if value < min_floor - 1e-12:
        raise ApiError(
            f"{name} cannot be lower than {min_floor} ({min_floor * 100:.0f}%)."
        )
    return value


def _parse_exclude(value: Any) -> list[str]:
    if value is None or value == "" or value == []:
        return []
    if isinstance(value, str):
        parts = [p.strip() for p in value.split(",") if p.strip()]
        return parts
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ApiError("exclude must be a list of attribute names.")
            out.append(item.strip())
        return out
    raise ApiError("exclude must be a list of attribute names.")


_MISSING = object()


def _parse_max_k(value: Any) -> int | None:
    """
    Largest itemset size to search.

    Omitted or "" -> DEFAULT_MAX_K. null / "none" / "all" / "unlimited" -> None
    (no limit). Otherwise a whole number >= 1; booleans, fractions such as 2.7,
    Infinity and NaN are rejected instead of being silently coerced.
    """
    bad = ApiError("max_k must be a whole number >= 1, or null for no limit.")
    if value is _MISSING:
        return DEFAULT_MAX_K
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip().lower()
        if text == "":
            return DEFAULT_MAX_K
        if text in ("none", "null", "all", "unlimited"):
            return None
        if not text.isascii() or not text.isdigit():
            raise bad
        value = int(text)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise bad
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise bad
        value = int(value)
    if value < 1:
        raise bad
    return value


def _parse_target(value: Any, known_attributes: list[str]) -> str | None:
    """Optional attribute the rules must predict (e.g. 'accident_severity')."""
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ApiError("target must be an attribute name.")
    name = value.strip()
    if "=" in name:
        raise ApiError("target expects an attribute name (e.g. 'accident_severity').")
    if name not in known_attributes:
        raise ApiError(
            f"Unknown target attribute: {name}. Valid attributes: "
            + ", ".join(known_attributes) + "."
        )
    return name


def _parse_min_lift(value: Any) -> float | None:
    """Optional minimum lift, a plain number >= 0 (not a percentage)."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ApiError("min_lift must be a number.")
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError as exc:
            raise ApiError("min_lift must be a number.") from exc
    if not isinstance(value, (int, float)):
        raise ApiError("min_lift must be a number.")
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ApiError("min_lift must be a finite number >= 0.")
    return value


def _parse_bool(value: Any, name: str, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "1", "yes"):
        return True
    if isinstance(value, str) and value.strip().lower() in ("false", "0", "no"):
        return False
    raise ApiError(f"{name} must be true or false.")


def _filter_transactions(
    transactions: list[set], exclude: list[str], known_attributes: list[str]
) -> list[set]:
    """Drop every item of the excluded attributes from each transaction."""
    if not exclude:
        return transactions
    if any("=" in name for name in exclude):
        raise ApiError(
            "exclude expects attribute names (e.g. 'city'), not item strings."
        )
    if SEVERITY_ATTRIBUTE in exclude:
        raise ApiError(f"{SEVERITY_ATTRIBUTE} cannot be excluded.")
    unknown = sorted(set(exclude) - set(known_attributes))
    if unknown:
        raise ApiError(
            "Unknown attribute(s) in exclude: " + ", ".join(unknown)
            + ". Valid attributes: " + ", ".join(known_attributes) + "."
        )
    prefixes = tuple(f"{name}=" for name in exclude)
    filtered = []
    for txn in transactions:
        kept = {item for item in txn if not item.startswith(prefixes)}
        if kept:
            filtered.append(kept)
    if not filtered:
        raise ApiError("No transactions remained after applying exclude.")
    return filtered


_EXTRA_KEYS = ("target", "min_lift", "include_itemsets")


def _mining_args():
    if request.method == "GET":
        payload = request.args
        min_support = payload.get("min_support", payload.get("support"))
        min_confidence = payload.get("min_confidence", payload.get("confidence"))
        exclude = payload.get("exclude")
        max_k = payload.get("max_k", _MISSING)
        raw_extra = {k: payload.get(k) for k in _EXTRA_KEYS}
    else:
        payload = request.get_json(silent=True)
        if payload is None:
            if request.data:
                raise ApiError("Request body must be valid JSON.")
            payload = {}
        if not isinstance(payload, dict):
            raise ApiError("Request body must be a JSON object.")
        min_support = payload.get("min_support", payload.get("support"))
        min_confidence = payload.get("min_confidence", payload.get("confidence"))
        exclude = payload.get("exclude")
        max_k = payload.get("max_k", _MISSING)
        raw_extra = {k: payload.get(k) for k in _EXTRA_KEYS}

    return {
        "min_support": _parse_threshold(
            min_support, "min_support", min_floor=MIN_SUPPORT_FLOOR
        ),
        "min_confidence": _parse_threshold(min_confidence, "min_confidence"),
        "exclude": _parse_exclude(exclude),
        "max_k": _parse_max_k(max_k),
        "min_lift": _parse_min_lift(raw_extra["min_lift"]),
        "include_itemsets": _parse_bool(
            raw_extra["include_itemsets"], "include_itemsets", True
        ),
        "raw_target": raw_extra["target"],
    }


def _cors_origins() -> list[str] | str:
    raw = os.environ.get("CORS_ORIGINS", "").strip()
    if not raw:
        return DEFAULT_CORS_ORIGINS
    if raw == "*":
        return "*"
    return [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]


def create_app(
    dataset_path: str | None = None, frontend_dist: str | None = None
) -> Flask:
    """
    dataset_path  : CSV to mine (default: backend/data/indian_roads_dataset.csv).
    frontend_dist : folder of the built frontend to serve at "/". Default: the
                    FRONTEND_DIST environment variable, else ../frontend/dist.
                    Nothing is served if it has no index.html.
    """
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024  # a mining request is a few hundred bytes
    CORS(app, resources={r"/api/*": {"origins": _cors_origins()}})

    path = dataset_path or DATASET_PATH
    state: dict[str, Any] = {
        "path": path,
        "transactions": None,
        "stats": None,
        "error": None,
    }

    try:
        state["transactions"], state["stats"] = load_and_preprocess(path)
    except PreprocessingError as exc:
        state["error"] = str(exc)

    def require_dataset():
        if state["transactions"] is None:
            raise ApiError(
                state["error"] or "Dataset is not loaded.",
                status_code=503,
            )
        return state["transactions"], state["stats"]

    @app.errorhandler(ApiError)
    def handle_api_error(exc: ApiError):
        return _error_payload(exc.message, exc.status_code)

    @app.errorhandler(AprioriError)
    def handle_apriori_error(exc: AprioriError):
        return _error_payload(str(exc), 400)

    @app.errorhandler(PreprocessingError)
    def handle_preproc_error(exc: PreprocessingError):
        return _error_payload(str(exc), 400)

    @app.errorhandler(404)
    def handle_404(_exc):
        return _error_payload("Not found.", 404)

    @app.errorhandler(405)
    def handle_405(_exc):
        return _error_payload("Method not allowed.", 405)

    @app.errorhandler(413)
    def handle_413(_exc):
        return _error_payload("Request body too large.", 413)

    @app.errorhandler(500)
    def handle_500(_exc):
        return _error_payload("Internal server error.", 500)

    @app.get("/api/health")
    def health():
        loaded = state["transactions"] is not None
        body = {
            "status": "ok" if loaded else "error",
            "project": "accident_pattern_discovery",
            "dataset_loaded": loaded,
            "transaction_count": (
                state["stats"]["transaction_count"] if state["stats"] else 0
            ),
        }
        if state["error"]:
            body["error"] = state["error"]
        return jsonify(body), (200 if loaded else 503)

    @app.get("/api/dataset/stats")
    def dataset_stats():
        _tx, stats = require_dataset()
        return jsonify(stats)

    @app.get("/api/dataset/preview")
    def dataset_preview():
        n = request.args.get("n", 10)
        try:
            n = int(n)
        except (TypeError, ValueError):
            raise ApiError("n must be an integer.")
        try:
            preview = get_dataset_preview(state["path"], n=n)
        except PreprocessingError as exc:
            raise ApiError(str(exc), status_code=503)
        return jsonify(preview)

    @lru_cache(maxsize=64)
    def mine_cached(min_support, min_confidence, max_k, exclude, target,
                    min_lift, include_itemsets):
        """
        The dataset is fixed, so one parameter set always gives one answer.
        Mining takes a few seconds at low support; repeated requests (and a
        user re-running the same analysis) are served from memory.
        """
        transactions, stats = require_dataset()
        exclude = list(exclude)
        working = _filter_transactions(transactions, exclude, stats["attributes_used"])
        result = run_apriori(
            working,
            min_support=min_support,
            min_confidence=min_confidence,
            max_k=max_k,
            target=target,
            min_lift=min_lift,
            include_itemsets=include_itemsets,
        )
        total_rules = len(result["association_rules"])
        result["association_rules"] = result["association_rules"][:MAX_RULES_RETURNED]
        result["metrics"]["rule_count"] = total_rules
        result["metrics"]["rules_returned"] = len(result["association_rules"])
        result["metrics"]["rules_capped"] = total_rules > len(result["association_rules"])
        result["metrics"]["max_rules_returned"] = MAX_RULES_RETURNED

        excluded = set(exclude)
        result["dataset"] = {
            "source_file": stats.get("source_file"),
            "transaction_count": result["metrics"]["transaction_count"],
            "distinct_item_count": len({i for t in working for i in t}),
            "attributes_used": [
                a for a in stats["attributes_used"] if a not in excluded
            ],
            "attribute_values": {
                a: v for a, v in stats["attribute_values"].items()
                if a not in excluded
            },
            "excluded_for_this_run": sorted(excluded),
        }
        result["disclaimer"] = (
            "These are patterns in this dataset, not real-world findings "
            "or causal claims."
        )
        return result

    app.extensions["mine_cache"] = mine_cached  # exposed for tests / diagnostics

    @app.route("/api/mine", methods=["GET", "POST"])
    def mine():
        _transactions, stats = require_dataset()
        args = _mining_args()
        target = _parse_target(args["raw_target"], stats["attributes_used"])
        if target and target in args["exclude"]:
            raise ApiError("target cannot also be listed in exclude.")
        # Sorted and de-duplicated so ["a", "b"] and ["b", "a"] share a cache entry.
        exclude = tuple(sorted(set(args["exclude"])))
        # Cached results are shared and must not be modified by callers.
        return jsonify(
            mine_cached(
                args["min_support"], args["min_confidence"], args["max_k"],
                exclude, target, args["min_lift"], args["include_itemsets"],
            )
        )

    # ---- built frontend (single-service deployment) ------------------------
    dist = os.path.abspath(
        frontend_dist or os.environ.get("FRONTEND_DIST") or DEFAULT_FRONTEND_DIST
    )
    if os.path.isfile(os.path.join(dist, "index.html")):

        @app.get("/", defaults={"path": ""})
        @app.get("/<path:path>")
        def frontend(path: str):
            if path == "api" or path.startswith("api/"):
                raise NotFound()  # unknown API routes stay JSON 404s
            if path and safe_join(dist, path) and os.path.isfile(safe_join(dist, path)):
                # Vite fingerprints files under /assets, so they can be cached for good.
                long_cache = path.startswith("assets/")
                return send_from_directory(
                    dist, path, max_age=31536000 if long_cache else 0
                )
            return send_from_directory(dist, "index.html", max_age=0)  # client-side app

    return app


# Flask CLI (`flask --app app run`) resolves `app` lazily so unit tests can
# import create_app() without loading the 20k-row CSV.
_cached_app = None


def __getattr__(name: str):
    global _cached_app
    if name == "app":
        if _cached_app is None:
            _cached_app = create_app()
        return _cached_app
    raise AttributeError(name)


if __name__ == "__main__":
    # Development server. In production use gunicorn (see the module docstring).
    create_app().run(
        debug=os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes"),
        port=int(os.environ.get("PORT", "5000")),
    )
