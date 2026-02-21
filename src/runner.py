"""
Data Quality Runner: orchestrates validation execution across tables.
Loads YAML configuration, instantiates validators, runs checks,
and routes results to alerting.
"""

import argparse
import logging
import os
import yaml
from datetime import datetime, timezone
from typing import Optional

from src.validators.base import ValidationResult, Status
from src.validators.schema_validator import SchemaValidator
from src.validators.freshness_validator import FreshnessValidator
from src.validators.completeness_validator import CompletenessValidator
from src.validators.anomaly_detector import AnomalyDetector
from src.alerting.slack_alerter import SlackAlerter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

VALIDATOR_REGISTRY = {
    "schema": SchemaValidator,
    "freshness": FreshnessValidator,
    "completeness": CompletenessValidator,
    "anomaly": AnomalyDetector,
}


class QualityRunner:
    """Orchestrate data quality validations from YAML configuration."""

    def __init__(self, config_path: str, connection=None):
        self.config = self._load_config(config_path)
        self.connection = connection
        self.results: list[ValidationResult] = []

        # Initialize alerter if configured
        slack_url = self.config.get("alerting", {}).get("slack_webhook_url") or os.getenv("SLACK_WEBHOOK_URL")
        self.alerter = SlackAlerter(slack_url) if slack_url else None

    def run(self) -> list[ValidationResult]:
        """Execute all configured validations and return results."""
        start_time = datetime.now(timezone.utc)
        pipeline_name = self.config.get("pipeline_name", "data-quality-check")
        logger.info(f"Starting quality run: {pipeline_name}")

        validations = self.config.get("validations", [])
        self.results = []

        for table_config in validations:
            table = table_config["table"]
            logger.info(f"Validating: {table}")

            for validator_config in table_config.get("validators", []):
                validator_type = validator_config["type"]

                if validator_type not in VALIDATOR_REGISTRY:
                    logger.warning(f"Unknown validator type: {validator_type}")
                    continue

                validator_class = VALIDATOR_REGISTRY[validator_type]
                validator = validator_class(table=table, config=validator_config)

                try:
                    results = validator.validate(self.connection)
                    self.results.extend(results)

                    for r in results:
                        log_fn = logger.warning if r.is_failure else logger.info
                        log_fn(f"  [{r.status.value.upper()}] {r.validator_type}: {r.message}")

                except Exception as e:
                    logger.error(f"  Validator {validator_type} crashed: {e}")
                    self.results.append(ValidationResult(
                        validator_type=validator_type,
                        table=table,
                        status=Status.ERROR,
                        severity=validator.severity,
                        message=f"Validator crashed: {str(e)}",
                    ))

        # Summary
        elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
        passed = sum(1 for r in self.results if r.status == Status.PASSED)
        failed = sum(1 for r in self.results if r.status == Status.FAILED)
        errors = sum(1 for r in self.results if r.status == Status.ERROR)

        logger.info(f"\nQuality Run Complete ({elapsed:.1f}s)")
        logger.info(f"  ✅ Passed: {passed}")
        logger.info(f"  ❌ Failed: {failed}")
        logger.info(f"  ⚠️  Errors: {errors}")
        logger.info(f"  Total: {len(self.results)} checks")

        # Alert on failures
        if self.alerter:
            failures = [r for r in self.results if r.is_failure]
            if failures:
                self.alerter.send_alert(self.results, pipeline_name)
            else:
                self.alerter.send_success(self.results, pipeline_name)

        return self.results

    @property
    def has_failures(self) -> bool:
        return any(r.is_failure for r in self.results)

    @property
    def has_critical_failures(self) -> bool:
        return any(r.is_critical for r in self.results)

    @staticmethod
    def _load_config(path: str) -> dict:
        with open(path, "r") as f:
            return yaml.safe_load(f)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Data Quality Framework")
    parser.add_argument("--config", required=True, help="Path to validation config YAML")
    args = parser.parse_args()

    runner = QualityRunner(config_path=args.config)
    results = runner.run()

    # Exit with error code if critical failures
    if runner.has_critical_failures:
        exit(1)
