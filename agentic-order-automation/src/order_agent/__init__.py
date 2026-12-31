"""Agentic order automation: purchase-order email to invoiced, shipped order."""
from .pipeline import Pipeline
from .mail_agent import MailAgent

__all__ = ["Pipeline", "MailAgent"]
