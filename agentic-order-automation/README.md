# Agentic Order Automation

An agentic AI system that turns purchase-order emails into invoiced, shipped orders, with a large language model (LLM) for understanding email and plain code for business rules.

This is a public demo with **sample data**. It is a simplified version of the design patterns behind a production system I built that runs a consumer brand's order-to-delivery operations 24x7 on AWS. No company code or data is included.

## What it does

1. **Reads** a purchase-order email and extracts it to structured JSON with an LLM (Amazon Bedrock, Claude).
2. **Checks approval** for distributor orders. They wait for a human approver (human-in-the-loop).
3. **Picks the warehouse** from live stock: the nearest one for marketplace orders, or the one that can supply everything (or the most value) for distributors.
4. **Creates the sales order and invoice** in the ERP, with a guard against duplicates.
5. **Books the courier** by distance (local delivery under 100 km, cargo above) and works out the box count.
6. **Replies** on the original email thread.
7. **Answers questions** through an LLM email agent with tool calling and retrieval over past cases (RAG).

```mermaid
flowchart LR
    A[PO email] --> B[LLM extraction]
    B --> C{Distributor?}
    C -- yes --> D[Wait for approver reply]
    D --> E
    C -- no --> E[Warehouse and stock check]
    E -- no stock --> X[Inform buyer, close PO]
    E --> F[Sales order]
    F --> G[Invoice]
    G --> H[Courier booking]
    H --> I[Reply on thread]
    F & G & H -. 2 failures .-> J[Hold and alert: Chat / SMS]
```

## Design choices

| Concern | Approach |
|---|---|
| Reliability | Every step is idempotent. A scheduled re-run continues from the first unfinished step. |
| Duplicates | An existing sales order for the PO is reused, never created twice. |
| Failures | Transient errors (timeouts, HTTP 429) are retried. After two failures the order is held and an alert is sent (AWS SNS for critical ones). |
| LLM vs code | The LLM reads unstructured email and writes replies. Stock, pricing and courier rules are plain code that can be tested. |
| Guardrails | The email agent uses read-only tools and only shows a sender their own company's orders. Price, discount and refund topics get a holding reply and are flagged for a person. |
| Human-in-the-loop | Distributor orders start only after approval. |
| Portability | The LLM, ERP, warehouse and courier sit behind small interfaces, and offline mocks run without AWS. |

## Run it

```bash
python run_demo.py          # offline, no AWS account needed
python -m pytest -q         # 7 tests: routing, approvals, retries, no-duplicate, guardrails
ORDER_AGENT_LLM=bedrock AWS_REGION=us-east-1 python run_demo.py   # real Claude on Amazon Bedrock
```

Only `boto3` is needed for Bedrock mode (`pip install -r requirements.txt`).

## Deploy on AWS (optional)

`template.yaml` is an AWS SAM template: a Lambda function on a 2-minute EventBridge schedule, Bedrock access, and an SNS alert topic.

```bash
cp -r sample_data src/   # the demo systems read sample data
sam build && sam deploy --guided
```

In production the fake systems in `systems.py` are replaced by API clients (ERP, order management system, courier). Order state is kept in DynamoDB, and the RAG memory uses Titan embeddings with Amazon S3 Vectors.

## Project layout

```
src/order_agent/
  pipeline.py    resumable PO pipeline with retries, holds and alerts
  rules.py       warehouse choice, box count, courier choice
  llm.py         Bedrock Converse API: JSON extraction and tool-calling agent loop (+ offline mock)
  mail_agent.py  email agent with tools, guardrails and escalation
  memory.py      retrieval over past cases (RAG)
  systems.py     fake ERP, warehouse and courier
  alerts.py      alerting (SNS)
src/lambda_handler.py   AWS Lambda entry point
tests/                  pytest suite
sample_data/            sample POs, warehouses, past cases
```

## Tech

Python, Amazon Bedrock (Claude), Converse API tool calling, RAG, AWS Lambda, EventBridge Scheduler, SNS, AWS SAM, pytest.

---
Author: Shivansh Tiwari, AI Automation Lead · [LinkedIn](https://www.linkedin.com/in/root-shivansh-tiwari/)
