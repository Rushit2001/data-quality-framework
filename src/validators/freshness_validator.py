"""
Freshness validator: checks that data has been updated within SLA thresholds.
Catches stale data before it reaches dashboards.
"""

import logging
from datetime import datetime, timezone, timedelta

from src.validators.base import BaseValidator, ValidationResult

logger = logging.getLogger(__name__)


class FreshnessValidator(BaseValidator):
    """Validate that table data meets freshness SLA requirements."""

    @property
    def validator_type(self) -> str:
        return "freshness"

    def validate(self, connection) -> list[ValidationResult]:
        timestamp_column = self.config.get("column", "created_at")
        max_delay_hours = self.config.get("max_delay_hours", 24)

        latest_ts = self._get_latest_timestamp(connection, timestamp_column)

        if latest_ts is None:
            return [self._fail(
                f"No data found in {self.table} or column '{timestamp_column}' is all NULL",
                {"column": timestamp_column, "max_delay_hours": max_delay_hours}
            )]

        # Calculate delay
        now = datetime.now(timezone.utc)
        if latest_ts.tzinfo is None:
            latest_ts = latest_ts.replace(tzinfo=timezone.utc)

        delay = now - latest_ts
        delay_hours = delay.total_seconds() / 3600

        details = {
            "column": timestamp_column,
            "latest_record": latest_ts.isoformat(),
            "max_delay_hours": max_delay_hours,
            "actual_delay_hours": round(delay_hours, 2),
            "checked_at": now.isoformat(),
        }

        if delay_hours > max_delay_hours:
            return [self._fail(
                f"Data freshness SLA violated: latest record is {delay_hours:.1f}h old "
                f"(threshold: {max_delay_hours}h)",
                details
            )]

        return [self._pass(
            f"Data freshness OK: latest record is {delay_hours:.1f}h old "
            f"(threshold: {max_delay_hours}h)",
            details
        )]

    def _get_latest_timestamp(self, connection, column: str):
        """Get the most recent timestamp from the table."""
        query = f"SELECT MAX({column}) FROM {self.table}"
        try:
            cursor = connection.cursor()
            cursor.execute(query)
            result = cursor.fetchone()
            return result[0] if result else None
        except Exception as e:
            logger.error(f"Failed to check freshness for {self.table}: {e}")
            return None
