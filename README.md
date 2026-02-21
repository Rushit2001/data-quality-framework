# Data Quality Framework

[![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white)](https://python.org)
[![Airflow](https://img.shields.io/badge/Airflow-2.8-017CEE?logo=apacheairflow&logoColor=white)](https://airflow.apache.org)
[![Tests](https://img.shields.io/badge/Tests-Passing-4CAF50)](tests/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A reusable, configuration-driven data quality validation engine for production data pipelines. Monitors **schema compliance**, **data freshness**, **completeness**, and **statistical anomalies** across datasets with automated Slack alerting and Airflow orchestration.

## Architecture

```mermaid
flowchart TB
    A[Validation Config<br/>YAML Rules] --> B[Quality Runner<br/>Orchestrator]

    B --> C[Schema<br/>Validator]
    B --> D[Freshness<br/>Validator]
    B --> E[Completeness<br/>Validator]
    B --> F[Anomaly<br/>Detector]

    C --> G{Results<br/>Aggregator}
    D --> G
    E --> G
    F --> G

    G -->|Pass| H[✅ Log Success]
    G -->|Fail| I[🚨 Slack Alert]
    G -->|All| J[📊 Quality Report]

    K[Airflow DAG] -->|Schedule| B

    style A fill:#FF9800,color:#fff
    style B fill:#2196F3,color:#fff
    style C fill:#4CAF50,color:#fff
    style D fill:#4CAF50,color:#fff
    style E fill:#4CAF50,color:#fff
    style F fill:#4CAF50,color:#fff
    style I fill:#F44336,color:#fff
    style K fill:#017CEE,color:#fff
```

## What This Solves

**Problem:** Data quality issues silently propagate through pipelines. By the time someone notices a broken dashboard or wrong metric, the bad data has already influenced decisions. Retroactively finding and fixing data issues costs 10x more than catching them at ingestion.

**Solution:** A proactive validation layer that runs automatically after every pipeline execution. Checks are defined in YAML configuration (no code changes needed to add new rules), failures trigger immediate Slack alerts with diagnostic context, and a quality report tracks trends over time.

## Validators

| Validator | What It Checks | Example |
|-----------|---------------|---------|
| **Schema** | Column names, data types, nullable constraints | "Column `user_id` must be STRING and NOT NULL" |
| **Freshness** | Data recency against SLA thresholds | "Table must have data from the last 2 hours" |
| **Completeness** | Null rates per column against thresholds | "Column `email` must be <5% null" |
| **Anomaly** | Statistical outliers using z-score detection | "Row count today is 3σ below 30-day average" |

## Project Structure

```
data-quality-framework/
├── src/
│   ├── __init__.py
│   ├── runner.py                    # Main orchestrator
│   ├── validators/
│   │   ├── __init__.py
│   │   ├── base.py                  # Abstract validator interface
│   │   ├── schema_validator.py      # Column type & constraint checks
│   │   ├── freshness_validator.py   # Data recency SLA checks
│   │   ├── completeness_validator.py # Null rate monitoring
│   │   └── anomaly_detector.py      # Z-score outlier detection
│   └── alerting/
│       ├── __init__.py
│       └── slack_alerter.py         # Slack webhook notifications
├── config/
│   ├── validation_config.yaml       # Global settings
│   └── sample_rules.yaml            # Example validation rules
├── dags/
│   └── data_quality_dag.py          # Airflow DAG
├── tests/
│   ├── test_validators.py
│   └── test_runner.py
├── setup.py
├── requirements.txt
├── .gitignore
└── README.md
```

## Quick Start

```bash
# Clone
git clone https://github.com/Rushit2001/data-quality-framework.git
cd data-quality-framework

# Install
pip install -r requirements.txt

# Run validations against a sample dataset
python -m src.runner --config config/sample_rules.yaml

# Run tests
pytest tests/ -v
```

## Configuration Example

Define validation rules in YAML — no code changes needed:

```yaml
validations:
  - table: "analytics.fct_orders"
    validators:
      - type: schema
        rules:
          - column: order_id
            dtype: string
            nullable: false
          - column: amount
            dtype: float
            nullable: false

      - type: freshness
        column: created_at
        max_delay_hours: 2
        severity: critical

      - type: completeness
        rules:
          - column: email
            max_null_pct: 5.0
          - column: user_id
            max_null_pct: 0.0

      - type: anomaly
        metric: row_count
        lookback_days: 30
        z_threshold: 3.0
```

## Sample Alert

When a validation fails, you get a Slack alert with full context:

```
🚨 DATA QUALITY ALERT — CRITICAL

Table: analytics.fct_orders
Validator: Freshness
Status: FAILED

Details:
  Latest record: 2026-02-21 08:15:00 UTC
  Expected within: 2 hours
  Current delay: 4 hours 23 minutes

Pipeline: dbt_ecommerce_pipeline
Run ID: 2026-02-21T12:00:00
```

## What I'd Do Differently at Scale

- **Store results in a quality metrics table** for trend dashboards showing quality scores over time.
- **Add Great Expectations integration** for more complex validation types (distributional checks, cross-table referential integrity).
- **Implement circuit breaker pattern** — automatically halt downstream pipelines when critical validations fail, preventing bad data propagation.
- **Add PagerDuty/OpsGenie integration** for critical alerts requiring immediate human response outside business hours.
- **Build a quality score dashboard** tracking per-table quality scores as a KPI for the data team.

## License

MIT
