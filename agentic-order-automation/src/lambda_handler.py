"""AWS Lambda entry point, triggered on a schedule by Amazon EventBridge.

Production flow: read new purchase-order emails, load each order's saved state
(for example from DynamoDB), run the pipeline, and save the state back. This
demo processes the email text passed in the event.
"""
from __future__ import annotations

import json

from order_agent import Pipeline

pipeline = Pipeline()


def handler(event, context=None):
    results = []
    for mail in event.get("emails", []):
        state = pipeline.extract(mail["body"], thread_id=mail.get("thread_id", ""))
        state = pipeline.run(state)
        results.append(state.to_dict())
    return {"statusCode": 200, "body": json.dumps(results, default=str)}
