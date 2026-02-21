"""
Abstract base class for all data quality validators.
All validators implement the same interface for consistent orchestration.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class Severity(Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class Status(Enum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"


@dataclass
class ValidationResult:
    """Standardized result from any validator."""
    validator_type: str
    table: str
    status: Status
    severity: Severity
    message: str
    details: dict = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    @property
    def is_failure(self) -> bool:
        return self.status in (Status.FAILED, Status.ERROR)

    @property
    def is_critical(self) -> bool:
        return self.is_failure and self.severity == Severity.CRITICAL

    def to_dict(self) -> dict:
        return {
            "validator_type": self.validator_type,
            "table": self.table,
            "status": self.status.value,
            "severity": self.severity.value,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp,
        }


class BaseValidator(ABC):
    """Abstract base class for validators."""

    def __init__(self, table: str, config: dict):
        self.table = table
        self.config = config
        self.severity = Severity(config.get("severity", "warning"))

    @abstractmethod
    def validate(self, connection) -> list[ValidationResult]:
        """Run validation checks and return results."""
        pass

    @property
    @abstractmethod
    def validator_type(self) -> str:
        """Return the type identifier for this validator."""
        pass

    def _pass(self, message: str, details: dict = None) -> ValidationResult:
        return ValidationResult(
            validator_type=self.validator_type,
            table=self.table,
            status=Status.PASSED,
            severity=self.severity,
            message=message,
            details=details or {},
        )

    def _fail(self, message: str, details: dict = None) -> ValidationResult:
        return ValidationResult(
            validator_type=self.validator_type,
            table=self.table,
            status=Status.FAILED,
            severity=self.severity,
            message=message,
            details=details or {},
        )

    def _error(self, message: str, details: dict = None) -> ValidationResult:
        return ValidationResult(
            validator_type=self.validator_type,
            table=self.table,
            status=Status.ERROR,
            severity=Severity.CRITICAL,
            message=message,
            details=details or {},
        )
