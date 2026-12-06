import asyncio
import base64
import os
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from fastapi import HTTPException
from starlette.requests import Request
from agent.experience_buffer import store_pending, consume_receipt
from models.feedback_model import FeedbackPayload
from security.receipts import verify_receipt


class ReceiptTests(unittest.TestCase):
    def payload(self):
        return FeedbackPayload(tables=["a", "b"], chosen_order=["b", "a"],
            latency_ms=4, exec_time_ms=3, active_connections=1,
            query_id=87654321, execution_id="unique-run")

    def register(self):
        store_pending(87654321, None, 0, ["a", "b"], ["a", "b"], [],
                      chosen_order=["b", "a"], execution_id="unique-run")

    def test_match_and_concurrent_replay(self):
        self.register()
        def consume(_):
            try:
                consume_receipt(self.payload())
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(1, sum(pool.map(consume, range(8))))

    def test_mismatch_does_not_consume_valid_run(self):
        self.register()
        invalid = self.payload().model_copy(update={"chosen_order": ["a", "b"]})
        with self.assertRaises(ValueError):
            consume_receipt(invalid)
        self.assertEqual(["b", "a"], consume_receipt(self.payload())["chosen_order"])

    def test_invalid_measurements(self):
        for value in [float("nan"), float("inf"), -2]:
            data = self.payload().model_dump()
            data["exec_time_ms"] = value
            with self.assertRaises(ValueError):
                FeedbackPayload(**data)

    def test_signature_rejects_modified_body(self):
        key = Ed25519PrivateKey.generate()
        body = b'{"query_id":1}'
        signature = base64.b64encode(key.sign(b"joinsense-feedback-v1\n" + body))
        async def check(content):
            async def receive():
                return {"type": "http.request", "body": content}
            request = Request({"type": "http", "headers": [(b"x-execution-signature", signature)]}, receive)
            await verify_receipt(request)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "public.pem"
            path.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo))
            with patch.dict(os.environ, {"JOINSENSE_FEEDBACK_PUBLIC_KEY": str(path)}):
                asyncio.run(check(body))
                with self.assertRaises(HTTPException):
                    asyncio.run(check(body + b" "))
