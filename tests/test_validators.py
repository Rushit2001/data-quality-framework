"""
Unit tests for data quality validators.
Uses mock database connections to test validation logic independently.
"""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone, timedelta

from src.validators.base import Status, Severity
from src.validators.schema_validator import SchemaValidator
from src.validators.freshness_validator import FreshnessValidator
from src.validators.completeness_validator import CompletenessValidator
from src.validators.anomaly_detector import AnomalyDetector


@pytest.fixture
def mock_connection():
    """Create a mock database connection."""
    conn = MagicMock()
    conn.cursor.return_value = MagicMock()
    return conn


class TestSchemaValidator:
    def test_valid_schema_passes(self, mock_connection):
        config = {
            "type": "schema",
            "rules": [
                {"column": "order_id", "dtype": "string", "nullable": False},
                {"column": "amount", "dtype": "float"},
            ]
        }
        validator = SchemaValidator(table="analytics.fct_orders", config=config)

        # Mock schema response
        mock_connection.cursor().fetchall.return_value = [
            ("order_id", "VARCHAR", "NO"),
            ("amount", "FLOAT", "YES"),
        ]

        results = validator.validate(mock_connection)
        assert all(r.status == Status.PASSED for r in results)

    def test_missing_column_fails(self, mock_connection):
        config = {
            "type": "schema",
            "rules": [{"column": "nonexistent_col", "dtype": "string"}]
        }
        validator = SchemaValidator(table="analytics.fct_orders", config=config)
        mock_connection.cursor().fetchall.return_value = [
            ("order_id", "VARCHAR", "NO"),
        ]

        results = validator.validate(mock_connection)
        assert any(r.status == Status.FAILED for r in results)
        assert "not found" in results[0].message.lower()


class TestFreshnessValidator:
    def test_fresh_data_passes(self, mock_connection):
        config = {"type": "freshness", "column": "created_at", "max_delay_hours": 2}
        validator = FreshnessValidator(table="analytics.fct_orders", config=config)

        # Data from 30 minutes ago
        recent = datetime.now(timezone.utc) - timedelta(minutes=30)
        mock_connection.cursor().fetchone.return_value = (recent,)

        results = validator.validate(mock_connection)
        assert results[0].status == Status.PASSED

    def test_stale_data_fails(self, mock_connection):
        config = {"type": "freshness", "column": "created_at", "max_delay_hours": 2}
        validator = FreshnessValidator(table="analytics.fct_orders", config=config)

        # Data from 5 hours ago
        stale = datetime.now(timezone.utc) - timedelta(hours=5)
        mock_connection.cursor().fetchone.return_value = (stale,)

        results = validator.validate(mock_connection)
        assert results[0].status == Status.FAILED
        assert "violated" in results[0].message.lower()

    def test_empty_table_fails(self, mock_connection):
        config = {"type": "freshness", "column": "created_at", "max_delay_hours": 2}
        validator = FreshnessValidator(table="analytics.fct_orders", config=config)
        mock_connection.cursor().fetchone.return_value = (None,)

        results = validator.validate(mock_connection)
        assert results[0].status == Status.FAILED


class TestCompletenessValidator:
    def test_low_null_rate_passes(self, mock_connection):
        config = {
            "type": "completeness",
            "rules": [{"column": "email", "max_null_pct": 5.0}]
        }
        validator = CompletenessValidator(table="analytics.dim_customers", config=config)
        # 2% null rate
        mock_connection.cursor().fetchone.return_value = (1000, 20, 2.0)

        results = validator.validate(mock_connection)
        assert results[0].status == Status.PASSED

    def test_high_null_rate_fails(self, mock_connection):
        config = {
            "type": "completeness",
            "rules": [{"column": "email", "max_null_pct": 5.0}]
        }
        validator = CompletenessValidator(table="analytics.dim_customers", config=config)
        # 15% null rate
        mock_connection.cursor().fetchone.return_value = (1000, 150, 15.0)

        results = validator.validate(mock_connection)
        assert results[0].status == Status.FAILED
        assert "15.0%" in results[0].message


class TestAnomalyDetector:
    def test_normal_value_passes(self, mock_connection):
        config = {
            "type": "anomaly",
            "metric": "row_count",
            "lookback_days": 30,
            "z_threshold": 3.0,
        }
        detector = AnomalyDetector(table="analytics.fct_orders", config=config)

        # Current: 1000 rows, historical average ~1000
        cursor_mock = mock_connection.cursor()
        cursor_mock.fetchone.return_value = (1000,)
        cursor_mock.fetchall.return_value = [(f"2026-02-{i}", 950 + i * 3) for i in range(1, 21)]

        results = detector.validate(mock_connection)
        assert results[0].status == Status.PASSED

    def test_insufficient_history_passes_with_warning(self, mock_connection):
        config = {
            "type": "anomaly",
            "metric": "row_count",
            "lookback_days": 30,
            "z_threshold": 3.0,
        }
        detector = AnomalyDetector(table="analytics.fct_orders", config=config)

        cursor_mock = mock_connection.cursor()
        cursor_mock.fetchone.return_value = (1000,)
        cursor_mock.fetchall.return_value = [(f"2026-02-{i}", 1000) for i in range(1, 4)]  # Only 3 days

        results = detector.validate(mock_connection)
        assert results[0].status == Status.PASSED
        assert "insufficient" in results[0].message.lower()
