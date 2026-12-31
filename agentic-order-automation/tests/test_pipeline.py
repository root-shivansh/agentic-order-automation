import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from order_agent import MailAgent, Pipeline  # noqa: E402
from order_agent.alerts import Alerts  # noqa: E402
from order_agent.models import Stage  # noqa: E402
from order_agent.systems import ERP, Warehouse  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "sample_data"
MKT = (DATA / "po_marketplace.txt").read_text()
DST = (DATA / "po_distributor.txt").read_text()


def test_marketplace_po_ships_from_nearest_and_drops_missing_stock():
    p = Pipeline()
    s = p.run(p.extract(MKT))
    assert s.stage == Stage.DONE
    assert s.warehouse == "WH-DEL"
    assert {l.sku for l in s.shipped_lines} == {"SKU-101", "SKU-103"}  # SKU-102 has no stock in Delhi
    assert s.courier == "LocalBike"  # under 100 km


def test_distributor_waits_for_approval_then_completes():
    p = Pipeline()
    s = p.run(p.extract(DST))
    assert s.stage == Stage.AWAITING_APPROVAL
    assert s.sales_order_id is None
    p.approve(s.po.po_number)
    s = p.run(s)
    assert s.stage == Stage.DONE
    assert s.warehouse == "WH-BLR"  # nearest that can supply everything


def test_rerun_never_duplicates_sales_order():
    p = Pipeline()
    s = p.run(p.extract(MKT))
    s.stage = Stage.STOCK_CHECKED  # simulate a crash after stock check
    p.run(s)
    assert len(p.erp.sales_orders) == 1


def test_two_failures_hold_order_and_alert():
    alerts = Alerts()
    p = Pipeline(erp=ERP(failure_rate=1.0), alerts=alerts)
    s = p.run(p.extract(MKT))
    assert s.stage == Stage.HELD
    assert alerts.sent and alerts.sent[0]["critical"] is True


def test_held_order_resumes_when_system_recovers():
    p = Pipeline(erp=ERP(failure_rate=1.0))
    s = p.run(p.extract(MKT))
    assert s.stage == Stage.HELD
    p.erp.failure_rate = 0.0
    s.attempts.clear()
    assert p.run(s).stage == Stage.DONE


def test_no_stock_closes_po():
    wh = Warehouse()
    for w in wh.warehouses.values():
        w["stock"] = {}
    p = Pipeline(warehouse=wh)
    assert p.run(p.extract(MKT)).stage == Stage.CLOSED_NO_STOCK


def test_mail_agent_hides_other_buyers_orders_and_flags_money_topics():
    p = Pipeline()
    s = p.run(p.extract(MKT))
    agent = MailAgent({s.po.po_number: s})
    own = agent.answer("QuickMart", f"status of {s.po.po_number}?")
    assert s.invoice_id in own["reply"]
    other = agent.answer("Someone Else", f"status of {s.po.po_number}?")
    assert s.invoice_id not in other["reply"]
    assert agent.answer("QuickMart", "Need a discount on PO-MKT-7781")["needs_person"]
