import asyncio
import base64
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import torch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from types import SimpleNamespace
from main import app
from routers import feedback, queryOptimizer


async def post_request(path, body, headers):
    messages = []
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}
    async def send(message):
        messages.append(message)
    await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": path, "raw_path": path.encode(),
        "query_string": b"", "root_path": "", "server": ("test", 80), "client": ("test", 1234),
        "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()]}, receive, send)
    status = next(message["status"] for message in messages if message["type"] == "http.response.start")
    content = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
    return status, json.loads(content)


class SecurityHttpTests(unittest.TestCase):
    def post(self, path, data=None, content=None, headers=None):
        body = json.dumps(data).encode() if content is None else content
        status, response = asyncio.run(post_request(path, body, headers or {"Content-Type": "application/json"}))
        return SimpleNamespace(status_code=status, text=str(response), json=lambda: response)

    def test_optimize_signed_feedback_replay_and_tampering(self):
        key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as directory:
            public = Path(directory) / "public.pem"
            public.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                serialization.PublicFormat.SubjectPublicKeyInfo))
            with patch.dict(os.environ, {"JOINSENSE_FEEDBACK_PUBLIC_KEY": str(public), "JOINSENSE_TRAINING": "off"}), \
                    patch.dict(feedback.optimizer_release, {"verified": True}), \
                    patch.dict(feedback.forest_release, {"verified": True}), \
                    patch.object(queryOptimizer, "build_state_tensor", return_value=torch.zeros(2, 14)), \
                    patch.object(feedback.detector, "predict", return_value=(False, 1)):
                decision = self.post("/optimize", data={"tables": ["t", "ci"],
                    "join_conditions": ["t,ci"], "original_sql": "SELECT 1"})
                self.assertEqual(200, decision.status_code)
                result = decision.json()
                body = json.dumps({"query_id": result["query_id"], "execution_id": result["execution_id"],
                    "tables": ["t", "ci"], "chosen_order": result["chosen_order"],
                    "latency_ms": 4, "exec_time_ms": 3, "wait_time_ms": 1, "active_connections": 1}).encode()
                headers = {"Content-Type": "application/json", "X-Execution-Signature":
                    base64.b64encode(key.sign(b"joinsense-feedback-v1\n" + body)).decode()}
                self.assertEqual(401, self.post("/feedback", content=body + b" ", headers=headers).status_code)
                response = self.post("/feedback", content=body, headers=headers)
                self.assertEqual(200, response.status_code, response.text)
                self.assertEqual("training_disabled", response.json()["training"]["mode"])
                self.assertEqual(409, self.post("/feedback", content=body, headers=headers).status_code)
