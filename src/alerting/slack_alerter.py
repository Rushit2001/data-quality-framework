"""
Slack alerter: sends formatted notifications for data quality failures.
Supports severity-based formatting and rich message blocks.
"""

import json
import logging
from typing import Optional
from urllib.request import Request, urlopen
from urllib.error import URLError

from src.validators.base import ValidationResult, Status, Severity

logger = logging.getLogger(__name__)


class SlackAlerter:
    """Send data quality alerts to Slack via webhook."""

    SEVERITY_EMOJI = {
        Severity.CRITICAL: "🚨",
        Severity.WARNING: "⚠️",
        Severity.INFO: "ℹ️",
    }

    STATUS_COLOR = {
        Status.PASSED: "#4CAF50",   # Green
        Status.FAILED: "#F44336",   # Red
        Status.ERROR: "#FF9800",    # Orange
    }

    def __init__(self, webhook_url: str, channel: Optional[str] = None):
        self.webhook_url = webhook_url
        self.channel = channel

    def send_alert(self, results: list[ValidationResult], pipeline_name: str = ""):
        """Send a consolidated alert for all failed validations."""
        failures = [r for r in results if r.is_failure]
        if not failures:
            logger.info("No failures to alert on")
            return

        max_severity = max(failures, key=lambda r: list(Severity).index(r.severity))
        emoji = self.SEVERITY_EMOJI.get(max_severity.severity, "⚠️")

        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} DATA QUALITY ALERT — {max_severity.severity.value.upper()}"
                }
            },
        ]

        if pipeline_name:
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Pipeline:* {pipeline_name}"}
            })

        for failure in failures:
            detail_lines = "\n".join(f"  {k}: {v}" for k, v in failure.details.items())
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*Table:* `{failure.table}`\n"
                        f"*Validator:* {failure.validator_type}\n"
                        f"*Status:* {failure.status.value.upper()}\n"
                        f"*Message:* {failure.message}\n"
                        f"```{detail_lines}```"
                    )
                }
            })
            blocks.append({"type": "divider"})

        # Summary
        passed = sum(1 for r in results if r.status == Status.PASSED)
        failed = len(failures)
        blocks.append({
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": f"✅ {passed} passed | ❌ {failed} failed | Total: {len(results)} checks"}]
        })

        self._post_message(blocks)

    def send_success(self, results: list[ValidationResult], pipeline_name: str = ""):
        """Send a brief success notification."""
        message = {
            "text": f"✅ All {len(results)} data quality checks passed for {pipeline_name}"
        }
        self._post_message(blocks=None, text=message["text"])

    def _post_message(self, blocks=None, text="Data Quality Alert"):
        """Post message to Slack webhook."""
        payload = {"text": text}
        if blocks:
            payload["blocks"] = blocks
        if self.channel:
            payload["channel"] = self.channel

        try:
            req = Request(
                self.webhook_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            response = urlopen(req, timeout=10)
            logger.info(f"Slack alert sent successfully: {response.status}")
        except URLError as e:
            logger.error(f"Failed to send Slack alert: {e}")
        except Exception as e:
            logger.error(f"Unexpected error sending Slack alert: {e}")
