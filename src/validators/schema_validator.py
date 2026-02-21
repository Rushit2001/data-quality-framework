"""
Schema validator: checks column existence, data types, and nullable constraints.
Catches upstream schema changes before they break downstream pipelines.
"""

import logging
from typing import Any

from src.validators.base import BaseValidator, ValidationResult

logger = logging.getLogger(__name__)


class SchemaValidator(BaseValidator):
    """Validate table schema against expected column definitions."""

    @property
    def validator_type(self) -> str:
        return "schema"

    def validate(self, connection) -> list[ValidationResult]:
        results = []
        rules = self.config.get("rules", [])

        # Get actual schema from database
        actual_columns = self._get_table_schema(connection)

        for rule in rules:
            col_name = rule["column"]
            expected_type = rule.get("dtype")
            nullable = rule.get("nullable", True)

            if col_name not in actual_columns:
                results.append(self._fail(
                    f"Column '{col_name}' not found in {self.table}",
                    {"expected_column": col_name, "available_columns": list(actual_columns.keys())}
                ))
                continue

            actual = actual_columns[col_name]

            # Check data type
            if expected_type and not self._type_matches(actual["type"], expected_type):
                results.append(self._fail(
                    f"Column '{col_name}' type mismatch: expected {expected_type}, got {actual['type']}",
                    {"column": col_name, "expected": expected_type, "actual": actual["type"]}
                ))
            else:
                results.append(self._pass(f"Column '{col_name}' type check passed"))

            # Check nullable constraint
            if not nullable and actual.get("nullable", True):
                results.append(self._fail(
                    f"Column '{col_name}' should be NOT NULL but allows nulls",
                    {"column": col_name}
                ))

        return results

    def _get_table_schema(self, connection) -> dict[str, dict]:
        """Query information_schema for table column metadata."""
        schema, table = self.table.rsplit(".", 1)
        query = f"""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_schema = '{schema}'
              AND table_name = '{table}'
            ORDER BY ordinal_position
        """
        try:
            cursor = connection.cursor()
            cursor.execute(query)
            columns = {}
            for row in cursor.fetchall():
                columns[row[0].lower()] = {
                    "type": row[1].lower(),
                    "nullable": row[2].upper() == "YES",
                }
            return columns
        except Exception as e:
            logger.error(f"Failed to get schema for {self.table}: {e}")
            return {}

    @staticmethod
    def _type_matches(actual_type: str, expected_type: str) -> bool:
        """Flexible type matching across database dialects."""
        type_map = {
            "string": ["varchar", "text", "string", "character varying"],
            "int": ["integer", "int", "bigint", "smallint", "number"],
            "float": ["float", "double", "decimal", "numeric", "real", "float8"],
            "bool": ["boolean", "bool"],
            "date": ["date"],
            "timestamp": ["timestamp", "timestamp_ntz", "timestamp_ltz", "datetime"],
        }
        expected_lower = expected_type.lower()
        actual_lower = actual_type.lower()

        if expected_lower in type_map:
            return actual_lower in type_map[expected_lower]
        return expected_lower == actual_lower
