"""LLM access: Amazon Bedrock (Claude) in production, a deterministic mock offline.

Set ORDER_AGENT_LLM=bedrock to use Bedrock. Anything else uses the mock, so the
demo and the tests run with no AWS account.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Callable

BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-sonnet-4-5-20250929-v1:0")


class LLM:
    """Small wrapper around the Bedrock Converse API with tool calling."""

    def __init__(self, mode: str | None = None):
        self.mode = (mode or os.getenv("ORDER_AGENT_LLM", "mock")).lower()
        self._client = None
        if self.mode == "bedrock":
            import boto3  # imported lazily so the mock needs no AWS SDK

            self._client = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "us-east-1"))

    # ---------- structured extraction ----------
    def extract_json(self, instruction: str, text: str) -> dict:
        if self.mode != "bedrock":
            return _mock_extract(text)
        prompt = (
            f"{instruction}\n\nReturn only valid JSON, no prose.\n\n<document>\n{text}\n</document>"
        )
        resp = self._client.converse(
            modelId=BEDROCK_MODEL_ID,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"temperature": 0, "maxTokens": 2000},
        )
        out = resp["output"]["message"]["content"][0]["text"]
        return json.loads(out[out.find("{") : out.rfind("}") + 1])

    # ---------- agent loop with tool calling ----------
    def run_agent(
        self,
        system: str,
        user_message: str,
        tools: dict[str, tuple[dict, Callable[..., Any]]],
        max_turns: int = 6,
    ) -> str:
        """Run a tool-calling loop. `tools` maps name -> (JSON schema, python function)."""
        if self.mode != "bedrock":
            return _mock_agent(user_message, tools)

        tool_config = {
            "tools": [
                {"toolSpec": {"name": n, "description": s.get("description", ""), "inputSchema": {"json": s}}}
                for n, (s, _) in tools.items()
            ]
        }
        messages = [{"role": "user", "content": [{"text": user_message}]}]
        for _ in range(max_turns):
            resp = self._client.converse(
                modelId=BEDROCK_MODEL_ID,
                system=[{"text": system}],
                messages=messages,
                toolConfig=tool_config,
                inferenceConfig={"temperature": 0.2, "maxTokens": 1500},
            )
            msg = resp["output"]["message"]
            messages.append(msg)
            if resp["stopReason"] != "tool_use":
                return "".join(c.get("text", "") for c in msg["content"]).strip()
            results = []
            for block in msg["content"]:
                if "toolUse" in block:
                    use = block["toolUse"]
                    _, fn = tools[use["name"]]
                    try:
                        result = fn(**use["input"])
                        status = "success"
                    except Exception as exc:  # surface tool errors to the model
                        result, status = {"error": str(exc)}, "error"
                    results.append(
                        {"toolResult": {"toolUseId": use["toolUseId"], "content": [{"json": result}], "status": status}}
                    )
            messages.append({"role": "user", "content": results})
        return "I could not finish this request; a team member will follow up."


# ---------------- offline mocks ----------------
_LINE = re.compile(r"^\s*([A-Z]{2,}-\d+)\s*[x×:,]\s*(\d+)(?:\s*@\s*([\d.]+))?", re.M)


def _mock_extract(text: str) -> dict:
    def find(label: str, default: str = "") -> str:
        m = re.search(rf"{label}\s*[:#]\s*(.+)", text, re.I)
        return m.group(1).strip() if m else default

    return {
        "po_number": find("PO Number"),
        "buyer": find("Buyer"),
        "buyer_type": find("Buyer Type", "marketplace").lower(),
        "ship_to_city": find("Ship To"),
        "lines": [
            {"sku": s, "quantity": int(q), "unit_price": float(p or 0)} for s, q, p in _LINE.findall(text)
        ],
    }


def _mock_agent(user_message: str, tools: dict) -> str:
    m = re.search(r"\b(PO-[\w-]+)\b", user_message)
    if m and "get_order_status" in tools:
        status = tools["get_order_status"][1](po_number=m.group(1))
        if "error" in status:
            return f"We could not find {m.group(1)}. A team member will check and revert."
        return (
            f"Order {status['po_number']} is at stage '{status['stage']}'"
            + (f", invoice {status['invoice_id']}" if status.get("invoice_id") else "")
            + (f", shipped via {status['courier']} (AWB {status['awb']})" if status.get("awb") else "")
            + "."
        )
    return "Thanks for your mail. A team member will revert shortly."
