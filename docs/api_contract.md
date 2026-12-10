# API Contract Documentation

## Overview
The backend Flask API serves endpoints for preprocessing data inspection and Apriori association rule mining.

Base URL: `http://localhost:5000`

---

## Endpoints

### 1. Health Check
- **Endpoint**: `GET /api/health`
- **Description**: Returns process and dataset load status.
- **Response** (`200 OK` or `503 Service Unavailable`):
  ```json
  {
    "status": "ok",
    "project": "accident_pattern_discovery",
    "dataset_loaded": true,
    "transaction_count": 20000
  }
  ```

---

### 2. Dataset Stats
- **Endpoint**: `GET /api/dataset/stats`
- **Description**: Returns preprocessing metadata, transaction counts, attribute value lists (for dropdown filters), and item frequencies.
- **Response** (`200 OK`):
  ```json
  {
    "transaction_count": 20000,
    "distinct_item_count": 62,
    "attributes_used": ["city", "road_type", "weather", ...],
    "attributes_excluded": {"casualties": "outcome of the accident (leakage) - correlates with severity", "risk_score": "..."},
    "missing_values_per_attribute": {"city": 0, "festival": 19885, ...},
    "warnings": [],
    "attribute_values": {
      "weather": ["rain", "fog", "clear"],
      "accident_severity": ["fatal", "major", "minor"]
    },
    "item_frequencies": [{"item": "weather=rain", "count": 6676, "support": 0.3338}, ...]
  }
  ```

---

### 3. Dataset Preview
- **Endpoint**: `GET /api/dataset/preview?n=10`
- **Parameters**: `n` (optional integer, defaults to 10).
- **Description**: Returns raw CSV column headers and the first `n` rows.
- **Response** (`200 OK`):
  ```json
  {
    "row_count": 20000,
    "columns": ["accident_id", "city", ...],
    "rows": [ ... ]
  }
  ```

---

### 4. Apriori Rule Mining
- **Endpoint**: `POST /api/mine` or `GET /api/mine`
- **Parameters / JSON Body**:
  - `min_support` (or `support`): Minimum support. A bare number is a **fraction** in `[0.01, 1]` (`0.05` = 5%, `1` = 100%). A percentage must be a string with a percent sign, e.g. `"5%"`. Bare numbers above 1 (e.g. `5`) are rejected with `400`, not guessed. **Floor is 1% (0.01).**
  - `min_confidence` (or `confidence`): Minimum confidence, same format; fraction in `(0, 1]` or a `"%"` string. In a query string, encode the percent sign: `min_confidence=50%25`.
  - `max_k`: Maximum itemset size, a whole number >= 1 (`3`, `"3"` and `3.0` are accepted). Defaults to `4`. Pass `null`, `"none"`, `"all"` or `"unlimited"` for no limit (slower: rule generation grows exponentially with itemset size). Fractions (`2.7`), booleans, `Infinity`, `NaN` and non-numeric text return `400`.
  - `exclude`: Optional list (or comma-separated string in a GET) of attribute names to leave out for this run, e.g. `["city"]`. Valid names are the `attributes_used` from `/api/dataset/stats`. Unknown names, item strings such as `"city=pune"`, and `accident_severity` return `400`.
  - `target`: Optional attribute name, e.g. `"accident_severity"`. When set, only rules that **predict** that attribute are returned (consequent = one `target=value` item). Unknown names, item strings and attributes also listed in `exclude` return `400`. Omit for all rules.
  - `min_lift`: Optional number `>= 0` (a plain ratio, never a percentage). Rules with a lower lift are dropped. Useful because most rules on this dataset have lift close to 1.0.
  - `include_itemsets`: Optional boolean, default `true`. Set `false` to leave out the `frequent_itemsets` list (the response is far smaller at low support); `metrics.frequent_itemset_count` is still reported.
- **Response** (`200 OK`):
  - `association_rules`: List of rules sorted by lift (descending), **capped at the top 500 rules**.
  - `frequent_itemsets`: List of discovered frequent itemsets with size, count, and support.
  - `metrics`:
    - `min_support`: float
    - `min_confidence`: float
    - `target`: string or null (echo of the request)
    - `min_lift`: float or null (echo of the request)
    - `transaction_count`: int
    - `distinct_item_count`: int
    - `frequent_itemset_count`: int
    - `rule_count`: int (true total number of rules discovered)
    - `rules_returned`: int (number of rules returned in response, capped at 500)
    - `rules_capped`: bool (`true` if total rules exceeded 500)
    - `max_rules_returned`: int (`500`)
    - `max_k`: int or null
    - `elapsed_seconds`: float
  - `dataset`: Metadata for this run: `attributes_used`, `attribute_values` and `distinct_item_count` reflect the attributes left after `exclude`; `excluded_for_this_run` lists what was removed.
  - `disclaimer`: Contextual guidance warning on synthetic data.

---

## Error Handling
Errors return standard JSON structure with HTTP status code `400` or `500`/`503`:
```json
{
  "error": "min_support cannot be lower than 0.01 (1%).",
  "status": 400
}
```
