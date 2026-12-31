"""The resumable purchase-order pipeline.

Each step is idempotent and records progress on the order state, so a scheduled
re-run (for example every 2 minutes from EventBridge) continues from the first
unfinished step. Transient failures are retried; after the retry budget the
order is held and a person is alerted.
"""
from __future__ import annotations

import logging
import time

from . import rules
from .alerts import Alerts
from .llm import LLM
from .models import LineItem, OrderState, PurchaseOrder, Stage
from .systems import ERP, Courier, TransientError, Warehouse

log = logging.getLogger("order_agent.pipeline")

EXTRACT_INSTRUCTION = (
    "Extract the purchase order as JSON with keys: po_number, buyer, buyer_type "
    "('marketplace' or 'distributor'), ship_to_city, lines (list of sku, quantity, unit_price)."
)
MAX_ATTEMPTS = 2


class Pipeline:
    def __init__(self, llm: LLM | None = None, erp: ERP | None = None, warehouse: Warehouse | None = None,
                 courier: Courier | None = None, alerts: Alerts | None = None, backoff_s: float = 0.0):
        self.llm = llm or LLM()
        self.erp = erp or ERP()
        self.wh = warehouse or Warehouse()
        self.courier = courier or Courier()
        self.alerts = alerts or Alerts()
        self.backoff_s = backoff_s
        self.approvals: set[str] = set()

    # ---------- intake ----------
    def extract(self, email_text: str, thread_id: str = "") -> OrderState:
        data = self.llm.extract_json(EXTRACT_INSTRUCTION, email_text)
        po = PurchaseOrder(
            po_number=data["po_number"],
            buyer=data["buyer"],
            buyer_type=data.get("buyer_type", "marketplace"),
            ship_to_city=data["ship_to_city"],
            lines=[LineItem(**l) for l in data["lines"]],
            thread_id=thread_id,
        )
        state = OrderState(po=po, stage=Stage.EXTRACTED)
        state.log(f"extracted {len(po.lines)} lines")
        return state

    def approve(self, po_number: str) -> None:
        """Human-in-the-loop: an approver's reply on the thread sets this."""
        self.approvals.add(po_number)

    # ---------- main loop ----------
    def run(self, state: OrderState) -> OrderState:
        steps = [
            (Stage.EXTRACTED, self._gate_approval),
            (Stage.STOCK_CHECKED, self._check_stock),
            (Stage.SALES_ORDER, self._sales_order),
            (Stage.INVOICED, self._invoice),
            (Stage.SHIPPED, self._ship),
            (Stage.REPLIED, self._reply),
        ]
        if state.stage in (Stage.DONE, Stage.CLOSED_NO_STOCK):
            return state
        if state.stage in (Stage.HELD, Stage.AWAITING_APPROVAL):
            state.stage = Stage.EXTRACTED if state.sales_order_id is None else Stage.SALES_ORDER
        order = [s for s, _ in steps]
        start = order.index(state.stage) if state.stage in order else 0
        for target, fn in steps[start:]:
            if not self._with_retry(state, target.value, fn):
                return state
            if state.stage in (Stage.AWAITING_APPROVAL, Stage.CLOSED_NO_STOCK):
                return state
        state.stage = Stage.DONE
        return state

    def _with_retry(self, state: OrderState, name: str, fn) -> bool:
        while True:
            try:
                fn(state)
                return True
            except TransientError as exc:
                n = state.attempts.get(name, 0) + 1
                state.attempts[name] = n
                state.log(f"{name}: attempt {n} failed ({exc})")
                if n >= MAX_ATTEMPTS:
                    state.stage, state.held_reason = Stage.HELD, f"{name} failed twice: {exc}"
                    self.alerts.notify(
                        problem=f"{state.po.po_number} stopped at {name}",
                        reason=str(exc),
                        solution="Will retry on the next scheduled run; check the system if it repeats.",
                        critical="429" in str(exc),
                    )
                    return False
                time.sleep(self.backoff_s * n)

    # ---------- steps ----------
    def _gate_approval(self, state: OrderState) -> None:
        if state.po.needs_approval and state.po.po_number not in self.approvals:
            state.stage = Stage.AWAITING_APPROVAL
            state.log("waiting for approver reply")

    def _check_stock(self, state: OrderState) -> None:
        code, lines = rules.pick_warehouse(state.po, self.wh)
        if not code:
            state.stage = Stage.CLOSED_NO_STOCK
            state.log("no stock in any warehouse: buyer informed, PO closed")
            return
        state.warehouse, state.shipped_lines = code, lines
        dropped = {l.sku for l in state.po.lines} - {l.sku for l in lines}
        state.log(f"warehouse {code}" + (f", dropped {sorted(dropped)}" if dropped else ""))
        state.stage = Stage.STOCK_CHECKED

    def _sales_order(self, state: OrderState) -> None:
        existing = self.erp.find_sales_order(state.po.po_number)  # duplicate guard
        state.sales_order_id = existing or self.erp.create_sales_order(
            state.po.po_number, state.po.buyer, [vars(l) for l in state.shipped_lines]
        )
        state.log(f"sales order {state.sales_order_id}" + (" (existing)" if existing else ""))
        state.stage = Stage.SALES_ORDER

    def _invoice(self, state: OrderState) -> None:
        state.invoice_id = self.erp.create_invoice(state.sales_order_id)
        state.stage = Stage.INVOICED
        state.log(f"invoice {state.invoice_id}")

    def _ship(self, state: OrderState) -> None:
        km = self.wh.distance_km(state.warehouse, state.po.ship_to_city)
        state.courier = rules.courier_for(km)
        boxes = rules.box_count(state.shipped_lines)
        state.awb = self.courier.book(state.courier, state.warehouse, state.po.ship_to_city, boxes)
        for l in state.shipped_lines:
            self.wh.reserve(state.warehouse, l.sku, l.quantity)
        state.stage = Stage.SHIPPED
        state.log(f"{state.courier} AWB {state.awb}, {boxes} box(es)")

    def _reply(self, state: OrderState) -> None:
        state.stage = Stage.REPLIED
        state.log("replied on the original thread")
