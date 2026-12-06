"""Authenticate execution receipts before they reach the learning handler."""
import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import HTTPException, Request


async def verify_receipt(request: Request):
    key_path = os.getenv("JOINSENSE_FEEDBACK_PUBLIC_KEY")
    if not key_path:
        raise HTTPException(503, "Feedback verification key is not configured")
    try:
        key = load_pem_public_key(Path(key_path).read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError("Ed25519 key required")
        signature = base64.b64decode(request.headers.get("X-Execution-Signature", ""), validate=True)
        key.verify(signature, b"joinsense-feedback-v1\n" + await request.body())
    except Exception as error:
        raise HTTPException(401, "Invalid execution receipt") from error
