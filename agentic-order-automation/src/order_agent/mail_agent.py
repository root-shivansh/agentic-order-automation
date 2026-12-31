"""LLM email agent that answers order questions using tools and past cases.

Guardrails:
- read-only tools; the agent never commits to prices, discounts or refunds
- an outside sender only sees orders for their own company
- topics about money or commitments are flagged for a person
"""
from __future__ import annotations

import re

from .llm import LLM
from .memory import CaseMemory
from .models import OrderState

SYSTEM = (
    "You are the order desk assistant. Answer briefly and politely from tool results only. "
    "Never promise prices, discounts, refunds or delivery dates beyond the data. "
    "If you cannot answer, say a team member will revert."
)
ESCALATE = re.compile(r"\b(price|discount|refund|margin|credit note|penalty)\b", re.I)


class MailAgent:
    def __init__(self, orders: dict[str, OrderState], llm: LLM | None = None, memory: CaseMemory | None = None):
        self.orders = orders
        self.llm = llm or LLM()
        self.memory = memory or CaseMemory()

    def answer(self, sender_company: str, message: str) -> dict:
        def get_order_status(po_number: str) -> dict:
            st = self.orders.get(po_number)
            if not st or st.po.buyer.lower() != sender_company.lower():
                return {"error": "not found"}  # never reveal another buyer's order
            return {k: v for k, v in {
                "po_number": po_number, "stage": st.stage.value, "invoice_id": st.invoice_id,
                "courier": st.courier, "awb": st.awb,
            }.items() if v}

        def search_past_cases(query: str) -> dict:
            return {"cases": self.memory.search(query)}

        tools = {
            "get_order_status": ({"type": "object", "description": "Status of one purchase order",
                                  "properties": {"po_number": {"type": "string"}}, "required": ["po_number"]},
                                 get_order_status),
            "search_past_cases": ({"type": "object", "description": "Similar past questions and answers",
                                   "properties": {"query": {"type": "string"}}, "required": ["query"]},
                                  search_past_cases),
        }
        if ESCALATE.search(message):
            # Money and commitment topics never get an automated answer.
            return {"reply": "Thanks for your mail. Our team will review this and revert shortly.",
                    "needs_person": True}
        reply = self.llm.run_agent(SYSTEM, message, tools)
        return {"reply": reply, "needs_person": False}
