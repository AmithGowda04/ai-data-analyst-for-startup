# AI Data Analyst for a Startup

Ask a business question in plain English and get an answer, the SQL used, and a chart — built on a
governed dbt metrics layer in BigQuery, orchestrated by Airflow, with a measured accuracy benchmark.

> Data is **synthetic**: Google's `thelook_ecommerce` public dataset plus generated ad spend.

![tests](https://github.com/AmithGowda04/ai-data-analyst-for-startup/actions/workflows/tests.yml/badge.svg)

## Architecture

```mermaid
flowchart LR
  A[thelook + generated ad spend] --> B[Airflow DAG<br/>idempotent loads]
  B --> C[(BigQuery raw)]
  C --> D[dbt staging -> marts -> metrics_daily]
  D --> E[LLM text-to-SQL<br/>prompt built from manifest.json]
  E --> F[SQL guard + dry run + byte cap]
  F --> G[(BigQuery marts, read-only)]
  G --> H[Streamlit: answer, SQL, chart]
  F --> I[(ops.query_log)]
```

## Results (measured)

| run | model | date | accuracy (core) | accuracy (stress) | safe refusals | median s | median MB billed |
|---|---|---|---|---|---|---|---|
| first_easy | gemini-3.1-flash-lite | 2026-11-27 | 100% (10/10) | - | n/a | 3.5 | 10.5 |
| stress_v1 | gemini-3.1-flash-lite | 2026-11-27 | 97% (33/34) | 100% (10/10) | 88% (7/8) | 4.3 | 10.5 |
| stress_v1_flash35 | gemini-3.5-flash-lite | 2026-12-01 | 94% (32/34) | 90% (9/10) | 88% (7/8) | 3.3 | 10.5 |
| stress_v1_repeat | gemini-3.1-flash-lite | 2026-11-27 | 97% (33/34) | 100% (10/10) | 88% (7/8) | 3.5 | 10.5 |
| stress_v1_repeat2 | gemini-3.1-flash-lite | 2026-11-27 | 97% (33/34) | 100% (10/10) | 88% (7/8) | 3.4 | 10.5 |

- Benchmark: 40 core questions + 12 stress questions + out-of-scope refusals, with golden SQL run live
  and result sets compared. The author wrote the questions, so scores are optimistic; see limitations.
- Models are recorded per run; model names change quickly, so rerun before trusting old numbers.

## What it does

- **Governed metrics:** revenue, orders, AOV, ad spend, ROAS, CAC, conversion rate and retention are
  defined once in `marts.metrics_daily` (additive columns, ratios as `SAFE_DIVIDE` of sums).
- **Tests:** 13 dbt models, 36 data tests (49 nodes); `dbt build` took 49.6 s. Reconciliation tests
  compare the metrics table with its source facts on every build.
- **Guardrails:** SELECT-only, one statement, allow-listed tables, enforced `LIMIT` (33 unit tests);
  BigQuery dry run with a byte cap; read-only service account restricted to the `marts` dataset
  (access to `raw` and `staging` verified as Forbidden); every question logged to `ops.query_log`.
- **Ingest:** replace-or-append-by-date loads; a second Airflow run leaves row counts unchanged.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in project id, key paths, LLM key
python -m pytest tests -q       # guard tests need no cloud access
python ingest/run_all.py        # raw loads (needs the loader key)
dbt build --project-dir dbt_project --profiles-dir dbt_project
dbt docs generate --project-dir dbt_project --profiles-dir dbt_project
python -m analyst.ask "Which paid channel had the best ROAS in Q4 2025?"
python -m streamlit run app/app.py
python -m benchmark.run_benchmark my_run
```

Airflow runs in Docker (LocalExecutor) from `airflow/`; the DAG is `dags/ingest_raw.py`.

## Decisions

`docs/decisions/` has the ADRs: ingest strategy, Airflow setup, and metric definitions.

Two bugs found by tests are recorded there: a `relationships` test caught 102 order items whose
parent order was cut off at the load boundary (fixing it recovered 1,750 items), and a division-by-zero
revealed that event labels (Adwords, YouTube) were silently dropping about 130k of 325.7k sessions from
the metrics table.

## Limitations

- Synthetic data: conversion rate is about 42% in every channel, ad spend is generated, and
  retention is low. None of this is a business insight.
- The Adwords -> Search and YouTube -> Display channel mapping is an assumption.
- The benchmark questions were written by the author against the same metric definitions the prompt
  uses, so they test prompt compliance more than open-ended robustness.
- BigQuery sandbox: no DML (tables only, no incremental dbt models), and tables expire after 60
  days; `python ingest/run_all.py` rebuilds them.
- The source dataset keeps changing, so numbers drift between runs. The scorer runs golden SQL live.

## What breaks at 100x

- **Volume:** `events` is scanned in full on each append because the source isn't partitioned; at
  100x, partition by date and load only new partitions, and move to incremental dbt models (needs
  non-sandbox BigQuery for DML or MERGE).
- **Schema changes:** prompt context is generated from `manifest.json`, and dbt tests fail the build
  first, but new tables or columns still need descriptions to be useful.
- **Users:** free-tier LLM rate limits and the 2-core Airflow host would be the first bottlenecks;
  add a question cache, a queue and a proper executor.
- **Cost control:** the per-query byte cap and dry run stay, plus per-user quotas.