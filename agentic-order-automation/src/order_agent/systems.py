"""Fake external systems (ERP, warehouse, courier) with sample data.

In a real deployment these are API clients (for example an ERP like Zoho Books,
an OMS for warehouse stock, and courier APIs). Keeping them behind small
interfaces lets the pipeline be tested without any live system.
"""
from __future__ import annotations

import itertools
import json
import random
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "sample_data"


class TransientError(Exception):
    """A retryable failure such as a timeout or an HTTP 429 rate limit."""


class Warehouse:
    def __init__(self, path: Path = DATA / "warehouses.json"):
        self.warehouses = json.loads(path.read_text())

    def stock(self, code: str, sku: str) -> int:
        return self.warehouses[code]["stock"].get(sku, 0)

    def distance_km(self, code: str, city: str) -> int:
        return self.warehouses[code]["distance_km"].get(city, 2000)

    def reserve(self, code: str, sku: str, qty: int) -> None:
        self.warehouses[code]["stock"][sku] = self.stock(code, sku) - qty


class ERP:
    def __init__(self, failure_rate: float = 0.0, seed: int = 7):
        self._so = itertools.count(1001)
        self._inv = itertools.count(5001)
        self.sales_orders: dict[str, dict] = {}
        self.invoices: dict[str, dict] = {}
        self._rng = random.Random(seed)
        self.failure_rate = failure_rate

    def _maybe_fail(self) -> None:
        if self._rng.random() < self.failure_rate:
            raise TransientError("ERP rate limit (HTTP 429)")

    def find_sales_order(self, po_number: str) -> str | None:
        for so_id, so in self.sales_orders.items():
            if so["po_number"] == po_number:
                return so_id
        return None

    def create_sales_order(self, po_number: str, customer: str, lines: list[dict]) -> str:
        self._maybe_fail()
        so_id = f"SO-{next(self._so)}"
        self.sales_orders[so_id] = {"po_number": po_number, "customer": customer, "lines": lines}
        return so_id

    def create_invoice(self, so_id: str) -> str:
        self._maybe_fail()
        inv_id = f"INV-{next(self._inv)}"
        self.invoices[inv_id] = {"sales_order": so_id}
        return inv_id


class Courier:
    _awb = itertools.count(900001)

    def book(self, partner: str, warehouse: str, city: str, boxes: int) -> str:
        return f"{partner[:3].upper()}{next(self._awb)}"
