# Accident Pattern Discovery Using Apriori

## Overview

Accident Pattern Discovery analyzes road accident records to identify frequently occurring combinations of accident-related factors using the Apriori association rule mining algorithm.

The project explores relationships among recorded attributes such as accident severity, traffic density, traffic signals, road type, weather, and time of day. An interactive dashboard lets users review dataset statistics, adjust minimum support and confidence thresholds, visualize accident data, and examine generated association rules.

The goal is to support exploratory road safety analysis of historical records. Discovered patterns describe associations in the dataset; they do not establish causation or real-world accident risk.

**Live demo:** https://accident-pattern-discovery.onrender.com/

> The demo runs on a free Render instance, so the first load after a period of inactivity can take up to a minute to wake up.

## Screenshots

![Dashboard overview](docs/screenshots/overview.png)

![Severity distribution and common conditions](docs/screenshots/charts.png)

![Discovered association rules](docs/screenshots/rules.png)


## Objectives

- Analyze the distribution of accident severity and other recorded factors.
- Identify frequent itemsets using the Apriori algorithm.
- Generate association rules between accident-related attributes.
- Evaluate rules using support, confidence, and lift.
- Provide an interactive dashboard for exploring results at different thresholds.
- Present findings clearly while distinguishing association from causation.

## Key Features

- **Dataset overview:** Displays the number of records, attributes, and other available statistics.
- **Accident severity analysis:** Visualizes the distribution of recorded severity categories.
- **Frequent factor analysis:** Highlights frequently occurring categorical values in the dataset.
- **Apriori pattern mining:** Finds frequent itemsets and generates rules using user-selected thresholds.
- **Interactive visualizations:** Explores dataset frequencies and compares rule confidence and lift.
- **Association-rule explorer:** Shows antecedents, consequents, support, confidence, lift, and plain-language interpretations.
- **Configurable analysis:** Lets users adjust minimum support, minimum confidence and an optional minimum lift.
- **Severity focus:** By default only rules that *predict* accident severity are shown; this can be switched off to explore associations between any attributes.
- **Honest summaries:** The dashboard reports the true number of matching rules (the table shows the top 500 by lift) and words its takeaway according to the lift, including "no meaningful association found".

## How It Works

1. **Data preprocessing:** Accident records are loaded and converted into transactions suitable for association rule mining.
2. **Frequent itemset generation:** Apriori identifies item combinations that meet the minimum support threshold.
3. **Association rule generation:** Rules are generated from frequent itemsets and filtered using the minimum confidence threshold.
4. **Rule evaluation:** Support, confidence, and lift describe the frequency and strength of observed associations.
5. **Visualization:** The frontend displays dataset statistics, charts, and discovered rules.

## Understanding the Metrics

| Metric | Description |
|---|---|
| **Support** | The proportion of all transactions containing the items in a rule. |
| **Confidence** | The proportion of transactions containing the antecedent that also contain the consequent. |
| **Lift** | Compares the observed association with the frequency expected if the antecedent and consequent were independent. A lift greater than 1 indicates a positive association under the standard definition; a lift close to 1 indicates little difference from the independence baseline; a lift below 1 indicates a negative association. |

## Technology Stack

- **Frontend:** React, Vite, Tailwind CSS, Plotly.js
- **Backend:** Python, Flask, gunicorn
- **Data processing:** pandas
- **Data mining:** Apriori association rule mining (own implementation, tested against a brute-force counter)
- **Communication:** REST API
- **Tooling:** pytest, ESLint, GitHub Actions, Docker

## Project Structure

```text
accident_pattern_discovery/
├── backend/
│   ├── app.py              Flask API (also serves the built frontend)
│   ├── apriori.py          Apriori and association rule generation
│   ├── preprocessing.py    CSV -> transactions
│   ├── data/               Dataset (CSV)
│   ├── tests/
│   └── requirements.txt
├── frontend/
│   ├── src/                React dashboard
│   └── package.json
├── docs/                   API contract, dataset notes, deployment guide
├── .github/                CI workflow and Dependabot config
├── Dockerfile
├── render.yaml
└── README.md
```

## Getting Started

### Prerequisites

- **Python 3.12 or newer** (3.13 recommended)
- **Node.js 22.13 or newer** (24+ also works). `npm install` stops with a clear message on older versions.
- Git

### 1. Clone the repository

```bash
git clone https://github.com/Methika2005/accident_pattern_discovery.git
cd accident_pattern_discovery
```

### 2. Set up and start the backend

**Windows (PowerShell):**

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

**macOS / Linux:**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

The API listens on <http://127.0.0.1:5000>. Check it with <http://127.0.0.1:5000/api/health>.

### 3. Set up and start the frontend

Open a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the local URL printed by Vite. During development Vite forwards `/api` requests to the Flask server, so start the backend first.

To run everything as one server instead, build the frontend (`npm run build` in `frontend`) and restart `python app.py`: Flask then serves the dashboard at <http://127.0.0.1:5000> as well.

### 4. Explore the analysis

1. Open the dashboard.
2. Review the dataset overview and visualizations.
3. Enter the minimum support and minimum confidence as fractions (for example `0.05` for 5%).
4. Optionally set a minimum lift, and choose whether to show only rules that predict accident severity.
5. Run the analysis.
6. Explore the generated association rules and their metrics.
7. Compare results obtained using different thresholds.

### 5. Run the tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest

cd ../frontend
npm run lint
```

The same checks run automatically on every push through GitHub Actions.

## API

The backend exposes a small JSON API under `/api`:

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Server and dataset status |
| `GET /api/dataset/stats` | Dataset statistics and item frequencies |
| `GET /api/dataset/preview` | First rows of the raw CSV |
| `GET` or `POST /api/mine` | Run Apriori: `min_support`, `min_confidence`, `max_k`, `exclude`, `target`, `min_lift` |

Thresholds are fractions (`0.05`) or percent strings (`"5%"`); a bare `5` is rejected rather than guessed. See [docs/api_contract.md](docs/api_contract.md) for every parameter and response field.

## Dataset

The project uses the [Indian Road Accident Dataset 2022-2025](https://www.kaggle.com/datasets/sehaj1104/indian-road-accident-dataset-20222025) from Kaggle (20,000 records, 24 columns), licensed [CC0 1.0 (public domain)](https://creativecommons.org/publicdomain/zero/1.0/). The data looks synthetic rather than official police records; see [docs/dataset_source.md](docs/dataset_source.md) for how each column is used, which ones are excluded and why.

## Findings on the Bundled Dataset

Measured with minimum support 1% and itemsets of up to 4 items. "Standard errors" compares each rule's confidence with the base rate of its consequent.

- **No usable pattern for accident severity.** Fatal, major and minor make up 14.9%, 29.9% and 55.1% of records. Across the 6,302 rules that predict severity, lift ranges only from 0.85 to 1.20, and just 6 rules differ from chance by more than 3 standard errors, where about 17 would be expected by chance alone. No combination of road, weather, time or traffic conditions in this data meaningfully changes the severity mix.
- **One genuine relationship: night and low traffic.** 64.5% of night-time records have low traffic density, against 35.3% overall (lift about 2). All 346 of the strongest rules (lift of at least 1.5, more than 6 standard errors from chance) contain both "low traffic density" and "night"; they are variations of this one pattern.
- **Everything else is close to independent.** 94.3% of the rules with confidence of at least 50% have a lift between 0.9 and 1.1.

This is what synthetic data would look like if traffic density depended on the hour of day and the other attributes were unrelated, so treat these results as properties of this dataset and read the [Limitations](#limitations). Finding no strong pattern is a valid result, and the dashboard says so rather than ranking noise.

## Deployment

The backend can serve the built dashboard, so the whole app deploys as a single service. A `Dockerfile` and a Render blueprint (`render.yaml`) are included:

```bash
docker build -t accident-pattern-discovery .
docker run --rm -p 8000:8000 accident-pattern-discovery
```

See [docs/deployment.md](docs/deployment.md) for Render, other hosts, environment variables and free-tier notes.

## Interpreting the Results

Discovered rules describe combinations of attributes that occur together in the analyzed records. For example, a rule may show that a particular traffic condition frequently co-occurs with a certain time of day or weather condition.

These patterns may be useful for further investigation. However, association rules do not establish causation, and frequently occurring attributes do not necessarily indicate increased accident risk.

## Limitations

- Results depend on the quality, completeness, and representativeness of the dataset.
- Association rules identify co-occurrence, not causal relationships.
- The selected support and confidence thresholds affect which patterns are discovered.
- Frequent patterns alone cannot establish real-world accident risk or predict future accidents.
- Findings should be interpreted in the context of the available records and attributes.
- The bundled dataset appears to be synthetic, so its patterns are properties of the data, not of Indian roads.
- Thousands of rules are tested at once, so a few will look notable by chance. Lift alone does not say whether a rule is statistically reliable.

## Future Scope

- Add a significance measure (for example a p-value or standard-error column) so chance patterns can be told apart from real ones.
- Evaluate the method on real accident records.
- Add filters for weather conditions, road types, times, and other attributes.
- Improve rule ranking and filtering to help users focus on relevant patterns.
- Explore additional data mining methods and evaluate their usefulness for road safety research.

## Contributors

Developed as a collaborative academic project on road accident pattern discovery using association rule mining.

## License

Add the applicable license information here.
