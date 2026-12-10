"""Tests for backend/app.py (Flask API)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

HEADER = (
    "accident_id,city,state,latitude,longitude,date,time,hour,day_of_week,"
    "is_weekend,road_type,lanes,traffic_signal,weather,visibility,temperature,"
    "traffic_density,cause,accident_severity,vehicles_involved,casualties,"
    "is_peak_hour,festival,risk_score"
)
ROW_A = (
    "0,Pune,Maharashtra,18.68,73.93,2023-10-22,5:00,5,Sunday,1,highway,3,1,"
    "fog,low,32,high,weather,fatal,2,2,0,None,0.85"
)
ROW_B = (
    "1,Mumbai,Maharashtra,18.81,72.79,2023-05-21,18:00,18,Monday,0,urban,4,0,"
    "clear,high,20,low,drunk driving,minor,4,3,1,Holi,0.1"
)
ROW_C = (
    "2,Pune,Maharashtra,18.70,73.90,2023-10-23,5:00,5,Sunday,1,highway,3,1,"
    "fog,low,32,high,weather,fatal,2,2,0,None,0.80"
)


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        fd, path = tempfile.mkstemp(suffix=".csv")
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join([HEADER, ROW_A, ROW_B, ROW_C]) + "\n")
        self.addCleanup(os.remove, path)
        self.app = create_app(dataset_path=path)
        self.client = self.app.test_client()

    def test_health_ok(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["dataset_loaded"])
        self.assertEqual(body["transaction_count"], 3)

    def test_stats_has_filter_values(self):
        res = self.client.get("/api/dataset/stats")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertIn("attribute_values", body)
        self.assertIn("weather", body["attribute_values"])
        self.assertIn("item_frequencies", body)

    def test_preview(self):
        res = self.client.get("/api/dataset/preview?n=2")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["row_count"], 3)
        self.assertEqual(len(body["rows"]), 2)
        self.assertIn("columns", body)

    def test_mine_post_returns_rules(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.5, "min_confidence": 0.5}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        self.assertIn("frequent_itemsets", body)
        self.assertIn("association_rules", body)
        self.assertIn("metrics", body)
        self.assertGreater(body["metrics"]["frequent_itemset_count"], 0)
        self.assertIn("disclaimer", body)

    def test_mine_get_accepts_percent_string(self):
        # "%" must be URL-encoded as %25 in a query string.
        res = self.client.get("/api/mine?min_support=50%25&min_confidence=50%25")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertEqual(res.get_json()["metrics"]["min_support"], 0.5)
        self.assertEqual(res.get_json()["metrics"]["min_confidence"], 0.5)

    def test_bare_number_above_one_is_rejected_not_guessed(self):
        for bad in (5, 50, 100, 1.5, "5"):
            res = self.client.post(
                "/api/mine",
                data=json.dumps({"min_support": 0.5, "min_confidence": bad}),
                content_type="application/json",
            )
            self.assertEqual(res.status_code, 400, bad)
            self.assertIn("min_confidence", res.get_json()["error"])

    def test_one_means_one_hundred_percent(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.5, "min_confidence": 1}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["metrics"]["min_confidence"], 1.0)

    def test_percent_string_bounds(self):
        for bad in ("0%", "101%", "-5%", "abc%"):
            res = self.client.post(
                "/api/mine",
                data=json.dumps({"min_support": 0.5, "min_confidence": bad}),
                content_type="application/json",
            )
            self.assertEqual(res.status_code, 400, bad)

    def test_missing_thresholds_are_400(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.2}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("min_confidence", res.get_json()["error"])

    def test_invalid_support_is_400(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0, "min_confidence": 0.5}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_support_below_floor_is_400(self):
        # 0.5% (0.005) is below the 1% (0.01) floor
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.005, "min_confidence": 0.5}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn("cannot be lower than 0.01", res.get_json()["error"])

        # Also test percent format below 1% (e.g. "0.5%")
        res_pct = self.client.get("/api/mine?min_support=0.5%25&min_confidence=0.5")
        self.assertEqual(res_pct.status_code, 400)
        self.assertIn("cannot be lower than 0.01", res_pct.get_json()["error"])

    def test_rules_returned_metric_present(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.5, "min_confidence": 0.5}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        metrics = body["metrics"]
        self.assertIn("rule_count", metrics)
        self.assertIn("rules_returned", metrics)
        self.assertEqual(metrics["rules_returned"], len(body["association_rules"]))
        self.assertLessEqual(metrics["rules_returned"], 500)

    def test_mine_accepts_max_k_none(self):
        # Only checks that null/"none" is passed through as "no limit". Support
        # 1.0 keeps mining trivial: with max_k=None, the near-identical rows in
        # this tiny fixture would otherwise produce ~1.6M rules and take ~30 s.
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 1.0, "min_confidence": 1.0, "max_k": None}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        self.assertIsNone(res.get_json()["metrics"]["max_k"])

        res_get = self.client.get("/api/mine?min_support=1&min_confidence=1&max_k=none")
        self.assertEqual(res_get.status_code, 200)
        self.assertIsNone(res_get.get_json()["metrics"]["max_k"])

    def test_mine_defaults_max_k_to_4(self):
        res = self.client.get("/api/mine?min_support=0.5&min_confidence=0.5")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["metrics"]["max_k"], 4)

    def test_max_k_accepts_whole_numbers_in_any_form(self):
        for given, want in ((2, 2), ("3", 3), (2.0, 2)):
            res = self.client.post(
                "/api/mine",
                data=json.dumps({"min_support": 0.5, "min_confidence": 0.5, "max_k": given}),
                content_type="application/json",
            )
            self.assertEqual(res.status_code, 200, given)
            self.assertEqual(res.get_json()["metrics"]["max_k"], want)

    def test_max_k_garbage_is_400_not_500_or_silently_coerced(self):
        for raw in ("2.7", "true", "false", '"abc"', '"-1"', "0", "-3", "[]", "{}",
                    "Infinity", "-Infinity", "NaN", '"2.5"', "1e400"):
            res = self.client.post(
                "/api/mine",
                data='{"min_support": 0.5, "min_confidence": 0.5, "max_k": %s}' % raw,
                content_type="application/json",
            )
            self.assertEqual(res.status_code, 400, raw)
            self.assertIn("max_k", res.get_json()["error"])

    def test_unknown_exclude_name_is_400_and_lists_valid_names(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.5, "min_confidence": 0.5,
                             "exclude": ["citty"]}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        err = res.get_json()["error"]
        self.assertIn("citty", err)
        self.assertIn("city", err)  # valid names are listed

    def test_exclude_item_string_is_400(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.5, "min_confidence": 0.5,
                             "exclude": ["city=pune"]}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_exclude_is_reflected_consistently_in_response(self):
        base = self.client.get("/api/mine?min_support=0.3&min_confidence=0.5").get_json()
        res = self.client.post(
            "/api/mine",
            data=json.dumps({"min_support": 0.3, "min_confidence": 0.5,
                             "exclude": ["city", "city", "road_type"]}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        ds = body["dataset"]
        self.assertEqual(ds["excluded_for_this_run"], ["city", "road_type"])
        self.assertNotIn("city", ds["attributes_used"])
        self.assertNotIn("road_type", ds["attributes_used"])
        self.assertNotIn("city", ds["attribute_values"])
        self.assertLess(ds["distinct_item_count"], base["dataset"]["distinct_item_count"])
        self.assertEqual(ds["distinct_item_count"], body["metrics"]["distinct_item_count"])
        for item in (i for r in body["association_rules"]
                     for i in r["antecedent"] + r["consequent"]):
            self.assertFalse(item.startswith(("city=", "road_type=")), item)

    def test_invalid_json_is_400(self):
        res = self.client.post(
            "/api/mine",
            data="{not-json",
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_cannot_exclude_severity(self):
        res = self.client.post(
            "/api/mine",
            data=json.dumps({
                "min_support": 0.5,
                "min_confidence": 0.5,
                "exclude": ["accident_severity"],
            }),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def _mine(self, **body):
        body.setdefault("min_support", 0.3)
        body.setdefault("min_confidence", 0.3)
        return self.client.post("/api/mine", data=json.dumps(body),
                                content_type="application/json")

    def test_target_restricts_consequents_and_is_reported(self):
        res = self._mine(target="accident_severity")
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        body = res.get_json()
        self.assertEqual(body["metrics"]["target"], "accident_severity")
        self.assertTrue(body["association_rules"])
        for r in body["association_rules"]:
            self.assertEqual(len(r["consequent"]), 1)
            self.assertTrue(r["consequent"][0].startswith("accident_severity="))

    def test_bad_target_is_400(self):
        for bad in ("citty", "accident_severity=fatal", 5):
            self.assertEqual(self._mine(target=bad).status_code, 400, bad)
        res = self._mine(target="city", exclude=["city"])
        self.assertEqual(res.status_code, 400)

    def test_min_lift_validation_and_effect(self):
        for bad in (-1, "abc", True, "nan"):
            self.assertEqual(self._mine(min_lift=bad).status_code, 400, bad)
        res = self._mine(min_lift=1.5)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(all(r["lift"] >= 1.5 for r in res.get_json()["association_rules"]))
        self.assertEqual(res.get_json()["metrics"]["min_lift"], 1.5)

    def test_include_itemsets_flag(self):
        res = self._mine(include_itemsets=False)
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["frequent_itemsets"], [])
        self.assertGreater(body["metrics"]["frequent_itemset_count"], 0)
        self.assertGreater(len(self._mine().get_json()["frequent_itemsets"]), 0)
        self.assertEqual(self._mine(include_itemsets="maybe").status_code, 400)
        res = self.client.get("/api/mine?min_support=0.3&min_confidence=0.3&include_itemsets=false")
        self.assertEqual(res.get_json()["frequent_itemsets"], [])

    def test_unknown_route(self):
        res = self.client.get("/api/nope")
        self.assertEqual(res.status_code, 404)


class HostingTestCase(unittest.TestCase):
    """Production behaviour: caching, CORS, serving the built frontend."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = self.tmp.name
        self.csv = os.path.join(root, "data.csv")
        with open(self.csv, "w", encoding="utf-8") as handle:
            handle.write("\n".join([HEADER, ROW_A, ROW_B, ROW_C]) + "\n")
        self.dist = os.path.join(root, "dist")
        os.makedirs(os.path.join(self.dist, "assets"))
        with open(os.path.join(self.dist, "index.html"), "w") as f:
            f.write("<!doctype html><title>app</title>")
        with open(os.path.join(self.dist, "assets", "index-abc123.js"), "w") as f:
            f.write("console.log(1)")
        with open(os.path.join(root, "secret.txt"), "w") as f:
            f.write("top secret")

    def make(self, **kw):
        return create_app(dataset_path=self.csv, **kw).test_client()

    def test_frontend_is_served_with_spa_fallback(self):
        client = self.make(frontend_dist=self.dist)
        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertIn(b"<title>app</title>", home.data)
        # unknown client-side route -> index.html, so a page refresh works
        self.assertIn(b"<title>app</title>", client.get("/some/route").data)
        asset = client.get("/assets/index-abc123.js")
        self.assertEqual(asset.status_code, 200)
        self.assertIn("max-age=31536000", asset.headers["Cache-Control"])
        self.assertNotIn("max-age=31536000", client.get("/").headers.get("Cache-Control", ""))

    def test_unknown_api_routes_are_json_404_not_the_frontend(self):
        client = self.make(frontend_dist=self.dist)
        for url in ("/api/nope", "/api", "/api/dataset/nope"):
            res = client.get(url)
            self.assertEqual(res.status_code, 404, url)
            self.assertEqual(res.get_json()["status"], 404, url)
        self.assertEqual(client.get("/api/health").status_code, 200)

    def test_path_traversal_cannot_read_files_outside_dist(self):
        client = self.make(frontend_dist=self.dist)
        for url in ("/../secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt",
                    "/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt"):
            res = client.get(url)
            self.assertNotIn(b"top secret", res.data, url)

    def test_nothing_is_served_without_a_build(self):
        client = self.make(frontend_dist=os.path.join(self.tmp.name, "missing"))
        self.assertEqual(client.get("/").status_code, 404)
        self.assertEqual(client.get("/api/health").status_code, 200)

    def test_identical_mining_requests_are_served_from_cache(self):
        app = create_app(dataset_path=self.csv)
        client = app.test_client()
        cache = app.extensions["mine_cache"]
        body = {"min_support": 0.5, "min_confidence": 0.5, "exclude": ["city", "road_type"]}
        first = client.post("/api/mine", json=body)
        # same request, exclude in another order / with a duplicate
        again = client.post("/api/mine", json={**body, "exclude": ["road_type", "city", "city"]})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json(), again.get_json())
        info = cache.cache_info()
        self.assertEqual((info.misses, info.hits), (1, 1))
        client.post("/api/mine", json={**body, "min_support": 0.6})
        self.assertEqual(cache.cache_info().misses, 2)

    def test_errors_are_not_cached_and_do_not_poison_later_requests(self):
        client = create_app(dataset_path=self.csv).test_client()
        bad = {"min_support": 0.5, "min_confidence": 0.5, "exclude": ["nope"]}
        self.assertEqual(client.post("/api/mine", json=bad).status_code, 400)
        self.assertEqual(client.post("/api/mine", json=bad).status_code, 400)
        ok = {"min_support": 0.5, "min_confidence": 0.5}
        self.assertEqual(client.post("/api/mine", json=ok).status_code, 200)

    def test_cors_only_for_configured_origins(self):
        client = self.make()
        dev = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(dev.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")
        evil = client.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(evil.headers.get("Access-Control-Allow-Origin"))

    def test_cors_origins_come_from_the_environment(self):
        from unittest import mock
        with mock.patch.dict(os.environ, {"CORS_ORIGINS": "https://a.example, https://b.example/"}):
            client = self.make()
        ok = client.get("/api/health", headers={"Origin": "https://b.example"})
        self.assertEqual(ok.headers.get("Access-Control-Allow-Origin"), "https://b.example")
        no = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        self.assertIsNone(no.headers.get("Access-Control-Allow-Origin"))

    def test_oversized_request_body_is_rejected(self):
        client = self.make()
        res = client.post("/api/mine", data="x" * 100_000, content_type="application/json")
        self.assertEqual(res.status_code, 413)


class MissingDatasetApiTest(unittest.TestCase):
    def test_health_503_when_csv_missing(self):
        app = create_app(dataset_path="data/does_not_exist.csv")
        res = app.test_client().get("/api/health")
        self.assertEqual(res.status_code, 503)
        self.assertFalse(res.get_json()["dataset_loaded"])


if __name__ == "__main__":
    unittest.main()
