"""
Completeness validator: monitors null rates per column against thresholds.
Catches data loss or broken upstream integrations.
"""

import logging
from src.validators.base import BaseValidator, ValidationResult

logger = logging.getLogger(__name__)


class CompletenessValidator(BaseValidator):
    """Validate column completeness (null percentage) against defined thresholds."""

    @property
    def validator_type(self) -> str:
        return "completeness"

    def validate(self, connection) -> list[ValidationResult]:
        results = []
        rules = self.config.get("rules", [])

        for rule in rules:
            column = rule["column"]
            max_null_pct = rule.get("max_null_pct", 5.0)

            null_stats = self._get_null_stats(connection, column)
            if null_stats is None:
                results.append(self._error(
                    f"Could not compute null stats for {self.table}.{column}"
                ))
                continue

            total_rows, null_count, null_pct = null_stats

            details = {
                "column": column,
                "total_rows": total_rows,
                "null_count": null_count,
                "null_pct": round(null_pct, 2),
                "max_null_pct": max_null_pct,
            }

            if null_pct > max_null_pct:
                results.append(self._fail(
                    f"Column '{column}' null rate {null_pct:.1f}% exceeds threshold {max_null_pct}%",
                    details
                ))
            else:
                results.append(self._pass(
                    f"Column '{column}' completeness OK: {null_pct:.1f}% null (threshold: {max_null_pct}%)",
                    details
                ))

        return results

    def _get_null_stats(self, connection, column: str):
        """Get null count and percentage for a column."""
        query = f"""
            SELECT
                COUNT(*) AS total_rows,
                SUM(CASE WHEN {column} IS NULL THEN 1 ELSE 0 END) AS null_count,
                100.0 * SUM(CASE WHEN {column} IS NULL THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0) AS null_pct
            FROM {self.table}
        """
        try:
            cursor = connection.cursor()
            cursor.execute(query)
            row = cursor.fetchone()
            return (row[0], row[1], row[2] or 0.0) if row else None
        except Exception as e:
            logger.error(f"Failed to check completeness for {self.table}.{column}: {e}")
            return None
