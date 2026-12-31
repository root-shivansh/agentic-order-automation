"""Data models shared across the pipeline."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class Stage(str, Enum):
    """Ordered steps of the purchase-order lifecycle.

    The pipeline is resumable: each order records the last stage it finished,
    so a re-run continues from the first unfinished step instead of repeating work.
    """

    RECEIVED = "received"
    EXTRACTED = "extracted"
    AWAITING_APPROVAL = "awaiting_approval"
    STOCK_CHECKED = "stock_checked"
    SALES_ORDER = "sales_order"
    INVOICED = "invoiced"
    SHIPPED = "shipped"
    REPLIED = "replied"
    DONE = "done"
    HELD = "held"
    CLOSED_NO_STOCK = "closed_no_stock"


STAGE_ORDER = [
    Stage.RECEIVED,
    Stage.EXTRACTED,
    Stage.STOCK_CHECKED,
    Stage.SALES_ORDER,
    Stage.INVOICED,
    Stage.SHIPPED,
    Stage.REPLIED,
    Stage.DONE,
]


@dataclass
class LineItem:
    sku: str
    quantity: int
    unit_price: float = 0.0


@dataclass
class PurchaseOrder:
    po_number: str
    buyer: str
    buyer_type: str  # "marketplace" or "distributor"
    ship_to_city: str
    lines: list[LineItem]
    thread_id: str = ""

    @property
    def needs_approval(self) -> bool:
        return self.buyer_type == "distributor"


@dataclass
class OrderState:
    po: PurchaseOrder
    stage: Stage = Stage.RECEIVED
    warehouse: Optional[str] = None
    shipped_lines: list[LineItem] = field(default_factory=list)
    sales_order_id: Optional[str] = None
    invoice_id: Optional[str] = None
    courier: Optional[str] = None
    awb: Optional[str] = None
    held_reason: Optional[str] = None
    attempts: dict[str, int] = field(default_factory=dict)
    history: list[str] = field(default_factory=list)

    def log(self, message: str) -> None:
        self.history.append(message)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["stage"] = self.stage.value
        return d
