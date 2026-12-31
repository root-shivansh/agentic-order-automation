"""Alerting for failures that need a person (production: Google Chat webhook and AWS SNS SMS)."""
from __future__ import annotations

import logging
import os

log = logging.getLogger("order_agent.alerts")


class Alerts:
    def __init__(self):
        self.sent: list[dict] = []
        self.sns_topic = os.getenv("ALERT_SNS_TOPIC_ARN")

    def notify(self, problem: str, reason: str, solution: str, critical: bool = False) -> None:
        alert = {"problem": problem, "reason": reason, "solution": solution, "critical": critical}
        self.sent.append(alert)
        log.warning("ALERT %s", alert)
        if critical and self.sns_topic:
            import boto3

            boto3.client("sns").publish(
                TopicArn=self.sns_topic,
                Message=f"P-0: {problem}\nReason: {reason}\nSolution: {solution}",
            )
