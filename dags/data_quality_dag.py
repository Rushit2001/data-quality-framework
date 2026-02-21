"""
Airflow DAG: runs data quality checks after pipeline completion.
Triggers Slack alerts on failures and blocks downstream tasks on critical issues.
"""

from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.empty import EmptyOperator

default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email_on_failure": True,
    "email": ["mailrushitshah@gmail.com"],
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}


def run_quality_checks(**context):
    """Execute all configured quality validations."""
    from src.runner import QualityRunner

    runner = QualityRunner(config_path="/opt/config/sample_rules.yaml")
    results = runner.run()

    # Push results to XCom for downstream decisions
    context["ti"].xcom_push(key="has_failures", value=runner.has_failures)
    context["ti"].xcom_push(key="has_critical", value=runner.has_critical_failures)
    context["ti"].xcom_push(key="total_checks", value=len(results))
    context["ti"].xcom_push(
        key="summary",
        value={
            "passed": sum(1 for r in results if r.status.value == "passed"),
            "failed": sum(1 for r in results if r.status.value == "failed"),
            "error": sum(1 for r in results if r.status.value == "error"),
        }
    )


def decide_next_step(**context):
    """Branch based on quality results: proceed or halt."""
    has_critical = context["ti"].xcom_pull(key="has_critical", task_ids="run_quality_checks")
    if has_critical:
        return "halt_pipeline"
    return "proceed_downstream"


with DAG(
    dag_id="data_quality_checks",
    default_args=default_args,
    description="Post-pipeline data quality validation with alerting",
    schedule_interval=None,  # Triggered by upstream pipeline
    start_date=datetime(2026, 1, 1),
    catchup=False,
    tags=["data-quality", "monitoring"],
) as dag:

    run_checks = PythonOperator(
        task_id="run_quality_checks",
        python_callable=run_quality_checks,
    )

    branch = BranchPythonOperator(
        task_id="check_results",
        python_callable=decide_next_step,
    )

    proceed = EmptyOperator(task_id="proceed_downstream")
    halt = EmptyOperator(task_id="halt_pipeline")

    run_checks >> branch >> [proceed, halt]
