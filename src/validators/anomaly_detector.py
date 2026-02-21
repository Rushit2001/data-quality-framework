"""
Anomaly detector: identifies statistical outliers using z-score analysis.
Compares current metrics against historical baselines to detect unexpected changes.
"""

import logging
import math
from datetime import datetime, timedelta, timezone

from src.validators.base import BaseValidator, ValidationResult

logger = logging.getLogger(__name__)


class AnomalyDetector(BaseValidator):
    """Detect statistical anomalies in table metrics using z-score analysis."""

    @property
    def validator_type(self) -> str:
        return "anomaly"

    def validate(self, connection) -> list[ValidationResult]:
        metric = self.config.get("metric", "row_count")
        lookback_days = self.config.get("lookback_days", 30)
        z_threshold = self.config.get("z_threshold", 3.0)

        # Get current value
        current_value = self._get_current_metric(connection, metric)
        if current_value is None:
            return [self._error(f"Could not compute current {metric} for {self.table}")]

        # Get historical values
        historical = self._get_historical_metrics(connection, metric, lookback_days)
        if len(historical) < 7:  # Need minimum history for meaningful stats
            return [self._pass(
                f"Insufficient history ({len(historical)} days) for anomaly detection on {self.table}. "
                f"Need at least 7 days. Current {metric}: {current_value:,}",
                {"current_value": current_value, "history_days": len(historical)}
            )]

        # Calculate z-score
        mean = sum(historical) / len(historical)
        variance = sum((x - mean) ** 2 for x in historical) / len(historical)
        std_dev = math.sqrt(variance) if variance > 0 else 0

        z_score = (current_value - mean) / std_dev if std_dev > 0 else 0

        details = {
            "metric": metric,
            "current_value": current_value,
            "historical_mean": round(mean, 2),
            "historical_std": round(std_dev, 2),
            "z_score": round(z_score, 2),
            "z_threshold": z_threshold,
            "lookback_days": lookback_days,
            "history_count": len(historical),
            "direction": "above" if z_score > 0 else "below",
        }

        if abs(z_score) > z_threshold:
            direction = "above" if z_score > 0 else "below"
            return [self._fail(
                f"Anomaly detected: {metric} ({current_value:,}) is {abs(z_score):.1f}σ {direction} "
                f"the {lookback_days}-day mean ({mean:,.0f}). Threshold: {z_threshold}σ",
                details
            )]

        return [self._pass(
            f"No anomaly: {metric} ({current_value:,}) is within {z_threshold}σ "
            f"of {lookback_days}-day mean ({mean:,.0f}). Z-score: {z_score:.2f}",
            details
        )]

    def _get_current_metric(self, connection, metric: str):
        """Get current value of the specified metric."""
        if metric == "row_count":
            query = f"SELECT COUNT(*) FROM {self.table}"
        else:
            query = f"SELECT {metric} FROM {self.table}"

        try:
            cursor = connection.cursor()
            cursor.execute(query)
            result = cursor.fetchone()
            return result[0] if result else None
        except Exception as e:
            logger.error(f"Failed to get current {metric} for {self.table}: {e}")
            return None

    def _get_historical_metrics(self, connection, metric: str, lookback_days: int) -> list[float]:
        """
        Get historical daily metric values for baseline comparison.
        Requires a date column (defaults to 'created_at') for daily aggregation.
        """
        date_column = self.config.get("date_column", "created_at")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%d")

        if metric == "row_count":
            query = f"""
                SELECT CAST({date_column} AS DATE) AS dt, COUNT(*) AS metric_value
                FROM {self.table}
                WHERE CAST({date_column} AS DATE) >= '{cutoff}'
                  AND CAST({date_column} AS DATE) < CURRENT_DATE()
                GROUP BY dt
                ORDER BY dt
            """
        else:
            query = f"""
                SELECT CAST({date_column} AS DATE) AS dt, SUM({metric}) AS metric_value
                FROM {self.table}
                WHERE CAST({date_column} AS DATE) >= '{cutoff}'
                  AND CAST({date_column} AS DATE) < CURRENT_DATE()
                GROUP BY dt
                ORDER BY dt
            """

        try:
            cursor = connection.cursor()
            cursor.execute(query)
            return [row[1] for row in cursor.fetchall() if row[1] is not None]
        except Exception as e:
            logger.error(f"Failed to get historical {metric} for {self.table}: {e}")
            return []
