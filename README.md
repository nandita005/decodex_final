# Regulatory Surveillance & Market Abuse Detection System

## Overview

An analytical surveillance pipeline that screens order and trade data for
potentially suspicious trading patterns and produces review-ready evidence
artifacts. It combines:

- **transaction / network analysis** - client-to-client trade graphs per
  (scrip, trade date) batch
- **graph-based pattern detection** - directed cycle detection, reciprocity
  and centrality metrics
- **market microstructure signals** - synchronized trading, shared
  infrastructure and price-deviation features
- **configurable risk scoring** - weights defined in `config.yaml`, validated
  at load time, scores bounded in [0, 1]
- **mechanism classification** - review labels backed by observable signals
- **evidence generation** - per-client records explaining *why* an entity was
  flagged, plus escalation and explanation reports

The pipeline is a **surveillance and triage tool**. Every score and label it
produces is an analytical prioritisation aid for human review - it is not a
regulatory, legal, or enforcement determination.

## Problem

Rule-based inspection of isolated trades misses relationships *between*
clients and accounts. Manipulation patterns such as circular trading
(A → B → C → A), coordinated two-sided activity, or repeated
near-simultaneous trading only become visible when trades are joined into a
network across counterparties and time. This project turns raw exchange-style
order/trade exports into a ranked, explainable review queue instead of a flat
list of transactions.

## Architecture

```
data/raw (orders, trades, watchlists)
   |
   v
preprocessing: load -> header canonicalisation -> cleaning (id/numeric
               normalisation, unusable-row removal)
   |
   v
scrip/date batching  (one batch per SCRIP_CODE x TRADE_DATE)
   |
   v
trade graph          (directed: seller -> buyer, edge weight = trade count)
   |
   +--> cycle detection        (strongly connected components + self-loops)
   +--> centrality metrics     (degree, betweenness, reciprocity)
   |
   v
microstructure features (sync, infra, price deviation, volume)
   |
   v
signal fusion         (five [0, 1] components per client)
   |
   v
risk scoring          (config-weighted sum, validated weights)
   |
   v
classification        (review labels from score bands + observed signals)
   |
   v
evidence generation   (per-client records, components, reasons)
   |
   +--> member (broker) risk aggregation
   |
   v
stage 3: integrate evidence -> composite score -> escalation -> explanations
   |
   v
outputs/  (tables, metrics, reports, graphs, evidence logs)
```

## Detection signals

Only signals that are actually computed by the code:

| Signal | Definition | Where |
|---|---|---|
| **Cycle (loop)** | Client lies on a directed cycle in the batch trade graph (non-trivial strongly connected component, or a self-trade). Representative cycles are listed as `A -> B -> C` rows. | `src/network_analysis/cycle_detection.py` |
| **Reciprocity** | Per-node share of incident edges that have a return edge (graph-level reciprocity also reported). | `src/network_analysis/centrality_metrics.py` |
| **Synchronization** | Share of a client's trades for which another trade with the *same client pair* occurred within ±`sync_window_seconds` (default 5 s). | `src/microstructure/price_volume.py` |
| **Infrastructure** | Share of a client's trades booked on **both sides to the same member code** (self-cross / shared-desk indicator). | `src/microstructure/price_volume.py` |
| **Price deviation** | `\|client median rate - batch median rate\| / batch median rate`, scaled so the largest deviation observed in the batch equals 1. | `src/microstructure/price_volume.py` |
| **Centrality (context)** | Degree centrality (used as `network_score` in evidence) and seeded betweenness centrality (computed, informational). | `src/network_analysis/centrality_metrics.py` |

Volume and average price are reported per batch as context.

## Risk scoring

The risk model is configured in [`config.yaml`](config.yaml):

```yaml
risk_weights:
  loop: 0.25
  reciprocity: 0.20
  sync: 0.20
  infra: 0.20
  price: 0.15

sync_window_seconds: 5
```

**Score definition** (all components are in [0, 1]):

```
risk_score = 0.25 * loop + 0.20 * reciprocity + 0.20 * sync
           + 0.20 * infra + 0.15 * price
```

- Weights are validated at startup (`src/config.py`): they must **exist**, be
  **numeric**, be **non-negative** and **sum to approximately 1.0**. Because
  the weights sum to 1 and every component is in [0, 1], the score is bounded
  in **[0, 1]** and reads as "share of the maximum possible weighted signal".
- Scores are computed **per batch**. For each client:
  - **final score** = mean of its per-batch scores (used for ranking),
  - **worst batch score** = max per-batch score (used for classification),
  - **stability** = `|max - mean|` (reported next to the score; low means the
    score is consistent across batches, high means a single batch drives it).
- Member (broker) risk = sum of the final scores of all linked clients.

**Classification thresholds** (`src/classification/mechanism_classifier.py`):

| Condition | Label |
|---|---|
| in a detected cycle **and** score > 0.5 | `Potential Circular Trading` |
| score > 0.65 **and** price component ≥ 0.5 | `Potential Pump and Dump` |
| score > 0.65 (otherwise) | `Coordinated Trading Indicators` |
| everything else | `Insufficient Evidence` |

> **Disclaimer:** these are heuristic thresholds over computed signals. The
> score is an analytical prioritisation score for triage. It is *not* a
> legally validated regulatory risk score and carries no regulatory or legal
> standing. Labels mean "flagged for review due to ...", never a finding of
> wrongdoing.

## Output

Every run regenerates the following artifacts under `outputs/`:

| Artifact | Contents |
|---|---|
| `tables/final_risk_results.csv` | one row per client: final/worst/mean scores, stability, batches, cycle flag, label, the five signal components |
| `tables/member_risk_results.csv` | one row per member: summed client risk, mean client score, linked/scored client counts |
| `tables/evidence_report.csv` | one row per client: label, scores, top contributing signals, plain-language reason |
| `tables/batch_results.csv` | per-batch stats: orders, trades, graph nodes/edges, cycle nodes, reciprocity, graph file |
| `tables/detected_cycles.csv` | representative cycles found per batch (`A -> B -> C`) |
| `metrics/metrics.json` | machine-readable run metrics (counts, risk statistics, label distribution, weights, file list) |
| `reports/summary_report.md` | human-readable summary of the run |
| `reports/escalation_report.json` | per escalated client: review priority, evidence types, confidence, stability, review note |
| `evidence_logs/evidence.json` | full per-client evidence records (components, weighted contributions, batch scores, reason) |
| `final_risk.json` | client id -> final score |
| `stage3_combined.json` | integrated per-client records (max/mean/stability/components) |
| `escalated.json` / `borderline.json` | top 12 / next 8 clients for review |
| `graphs/*.png` | per-batch trade networks (red = nodes on detected cycles); rendered for batches with 10-1200 nodes, top 100 nodes drawn |

## Installation

Requires Python 3.10+ (validated on Python 3.14).

```bash
cd decodex_final
python -m venv .venv

# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
.venv\Scripts\activate

pip install -r requirements.txt
```

## Running

```bash
python run_pipeline.py
```

The run is deterministic (seeded betweenness sampling and graph layout) and
prints a stage-by-stage log plus a final summary. Stage 3 (evidence
integration, composite scoring, escalation, explanations) also runs inside
`run_pipeline.py`; it can be re-run standalone from an existing
`outputs/evidence_logs/evidence.json` with:

```bash
python -m src.s3.run_stage3
```

## Testing

```bash
python -m pytest -q
```

The suite (62 tests) uses small synthetic fixtures and covers configuration
validation, data loading and cleaning, batching, graph construction, cycle
detection, centrality, microstructure features, signal fusion, risk scoring,
classification, evidence generation and stage 3. Tests are deterministic and
do not read the raw data files.

## Project structure

```
decodex_final/
├── config.yaml                  # risk weights + sync window (validated at load)
├── run_pipeline.py              # end-to-end entry point
├── requirements.txt
├── pytest.ini
├── data/
│   ├── raw/
│   │   ├── orders/              # raw vendor order exports (.xls)
│   │   ├── trades/              # raw vendor trade exports (.xls)
│   │   └── suspicious_list/     # exchange watchlists (not used as features)
│   └── processed/               # reserved for intermediate data
├── src/
│   ├── config.py                # config loading + weight validation
│   ├── preprocessing/
│   │   ├── load_data.py         # file loading, header canonicalisation, xlrd shim
│   │   ├── clean_orders.py      # order cleaning
│   │   ├── clean_trades.py      # trade cleaning + id normalisation
│   │   └── build_scrip_date_batches.py
│   ├── network_analysis/
│   │   ├── build_trade_graph.py # client graph, member-client graph, visuals
│   │   ├── cycle_detection.py   # SCC-based cycles + examples
│   │   ├── centrality_metrics.py
│   │   ├── community_detection.py   # prototype (unused by pipeline)
│   │   └── hidden_network.py        # prototype (unused by pipeline)
│   ├── microstructure/
│   │   ├── price_volume.py      # sync / infra / price-deviation signals
│   │   ├── pump_dump.py         # prototype (unused by pipeline)
│   │   ├── spoofing.py          # prototype (unused by pipeline)
│   │   └── wash_trading.py      # prototype (unused by pipeline)
│   ├── reasoning_engine/
│   │   ├── signal_fusion.py     # component assembly
│   │   ├── contradiction_logic.py   # prototype (unused by pipeline)
│   │   └── intent_vs_outcome.py     # prototype (unused by pipeline)
│   ├── risk_scoring/
│   │   └── client_risk.py       # weighted client + member scores
│   ├── classification/
│   │   └── mechanism_classifier.py
│   ├── explainability/
│   │   └── evidence_generator.py
│   └── s3/                      # evidence integration -> escalation stage
│       ├── integrate_evidence.py
│       ├── compute_composite_risk.py
│       ├── select_escalation.py
│       ├── generate_explanations.py
│       └── run_stage3.py        # standalone rerun entry point
├── tests/                       # pytest suite (synthetic fixtures)
└── outputs/                     # generated each run (git-ignored)
    ├── tables/  reports/  metrics/  graphs/  evidence_logs/
```

## Example output

Actual output from running `python run_pipeline.py` on the bundled dataset:

```
===== PIPELINE COMPLETE =====
Orders: 647137
Trades: 294102
Suspicious records: 113
Batches processed: 13
Graphs generated: 9
Cycle-related entities: 25212
Clients scored: 41483
Classified for review: 434
Evidence records: 41483
Members with risk score: 561
Escalated: 12
Risk statistics: {'min': 0.0, 'mean': 0.2139, 'median': 0.2704, 'p95': 0.4127, 'max': 0.7543}
Label distribution: {'Insufficient Evidence': 41049, 'Potential Circular Trading': 434}
```

Top of `outputs/tables/final_risk_results.csv`:

```csv
client_id,final_score,worst_batch_score,stability,batches_observed,in_cycle,label,signal_loop,...
M152300,0.7543,0.7543,0.0,1,True,Potential Circular Trading,1.0,...
H20DRN745,0.7063,0.7063,0.0,1,True,Potential Circular Trading,1.0,...
36B081,0.6931,0.6931,0.0,1,True,Potential Circular Trading,1.0,...
```

Example evidence record from `outputs/evidence_logs/evidence.json`:

```json
{
  "label": "Potential Circular Trading",
  "risk_score": 0.7543,
  "components": {"loop": 1.0, "reciprocity": 1.0, "sync": 1.0, "infra": 0.0, "price": 0.6953},
  "in_cycle": true,
  "reason": "Flagged for review due to elevated signals: loop (weighted contribution 0.250), reciprocity (weighted contribution 0.200), sync (weighted contribution 0.200), price (weighted contribution 0.104)."
}
```

Example cycle from `outputs/tables/detected_cycles.csv`:

```csv
batch,cycle
554412_17-Jul-2007,S81001 -> U61 -> Y2PJ006
554412_20-Jul-2007,L16WN -> X3OS23
```

Example escalation note from `outputs/reports/escalation_report.json`:

```json
{
  "classification": "Medium review priority",
  "confidence": "HIGH",
  "evidence_type": ["loop", "reciprocity", "sync", "price"],
  "final_score": 0.6931,
  "signal_label": "Potential Circular Trading",
  "stability": 0.0,
  "review_note": "Flagged for analyst review based on computed signals; this is not a finding of market abuse or a regulatory determination."
}
```

## Limitations

- **Data**: historical order/trade exports (2007, legacy `.xls`) bundled for
  reproducibility. There is no production market feed, no live connectivity
  and no streaming ingestion.
- **Two trade files** declare a BIFF4 workbook while containing more rows
  than BIFF4 allows; `load_data.py` lifts xlrd's internal row-limit guard to
  read them (documented compatibility shim). **Two empty watchlist CSVs** are
  skipped and reported on every run.
- **No ground-truth validation**: the exchange watchlist
  (`data/raw/suspicious_list`) is deliberately *not* used as a model feature
  (that would leak labels into scoring). Scores and labels are therefore
  heuristic and have not been calibrated or validated against enforcement
  outcomes.
- **Not a determination**: outputs are review triage, never findings of
  market abuse, and carry no legal or regulatory standing.
- **Rule-based, not ML**: there is no trained model, no anomaly-detection
  model calibration and no confidence estimation beyond cross-batch score
  stability.
- **Visualisation caps**: graphs are rendered only for batches with 10-1200
  nodes and only the 100 densest nodes are drawn.
- **Observed label coverage**: on the bundled dataset only
  `Potential Circular Trading` and `Insufficient Evidence` are produced; the
  `Potential Pump and Dump` and `Coordinated Trading Indicators` branches are
  implemented and unit-tested but not triggered by this data.
- `outputs/` artifacts are regenerated on each run and are not committed.

## Future improvements

- streaming / intraday ingestion with incremental graph updates
- temporal graph analytics (weighted windows instead of whole-day batches)
- richer anomaly detection (volume shocks, order-cancel ratios, spoofing
  patterns using the existing prototypes)
- model calibration against labelled outcomes; threshold tuning
- analyst dashboard over the CSV/JSON artifacts
- alerting and run monitoring (drift, data quality checks)
- integration with regulatory reporting workflows
