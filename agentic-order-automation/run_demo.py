"""Run the full flow on the sample purchase orders (no AWS needed).

    python run_demo.py
    ORDER_AGENT_LLM=bedrock python run_demo.py   # use Amazon Bedrock (Claude)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from order_agent import MailAgent, Pipeline  # noqa: E402

DATA = Path(__file__).parent / "sample_data"


def show(state):
    print(f"\n== {state.po.po_number} ({state.po.buyer}) -> {state.stage.value}")
    for line in state.history:
        print("   -", line)


def main():
    p = Pipeline()
    orders = {}

    mkt = p.run(p.extract((DATA / "po_marketplace.txt").read_text(), thread_id="t-1"))
    show(mkt)
    orders[mkt.po.po_number] = mkt

    dst = p.run(p.extract((DATA / "po_distributor.txt").read_text(), thread_id="t-2"))
    show(dst)
    print("   (approver replies 'approved' on the thread)")
    p.approve(dst.po.po_number)
    dst = p.run(dst)
    show(dst)
    orders[dst.po.po_number] = dst

    agent = MailAgent(orders)
    print("\n== Mail agent")
    for company, msg in [
        ("QuickMart", "Hi, what is the status of PO-MKT-7781?"),
        ("QuickMart", "Please share status of PO-DST-3302"),
        ("Sunrise Distributors", "Can you give an extra discount on PO-DST-3302?"),
    ]:
        out = agent.answer(company, msg)
        flag = "  [flagged for a person]" if out["needs_person"] else ""
        print(f"   {company}: {msg}\n   -> {out['reply']}{flag}")


if __name__ == "__main__":
    main()
