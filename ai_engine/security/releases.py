"""Verify immutable releases before deserialization and persist rollback protection."""
from contextlib import closing
import base64
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def load_release(kind, deserialize):
    directory = Path(os.environ["JOINSENSE_RELEASE_DIR"])
    manifest_bytes = (directory / (kind + ".json")).read_bytes()
    key = load_pem_public_key(Path(os.environ["JOINSENSE_RELEASE_PUBLIC_KEY"]).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Ed25519 public key required")
    signature = base64.b64decode((directory / (kind + ".sig")).read_bytes(), validate=True)
    key.verify(signature, b"joinsense-release-v1\n" + manifest_bytes)
    manifest = json.loads(manifest_bytes)
    version = manifest["version"]
    if manifest["kind"] != kind or type(version) is not int or version < 1:
        raise ValueError("Invalid release identity")
    artifact = (directory / (kind + ".bin")).read_bytes()
    digest = hashlib.sha256(artifact).hexdigest()
    if digest != manifest["sha256"]:
        raise ValueError("Release file digest mismatch")
    # Keep this state outside release directories and protect it with service ACLs.
    state = Path(os.environ["JOINSENSE_RELEASE_STATE"])
    state.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(state, timeout=10)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS releases (kind TEXT PRIMARY KEY, version INTEGER, digest TEXT)")
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("SELECT version, digest FROM releases WHERE kind=?", (kind,)).fetchone()
        if previous and (version < previous[0] or (version == previous[0] and digest != previous[1])):
            raise ValueError("Release rollback or version reuse rejected")
        result = deserialize(artifact)
        if result is False:
            raise ValueError("Release is incompatible with this service")
        db.execute("INSERT OR REPLACE INTO releases VALUES (?, ?, ?)", (kind, version, digest))
        db.commit()
    return version


def activate(kind, deserialize):
    try:
        return {"verified": True, "version": load_release(kind, deserialize)}
    except Exception as error:
        print(f"[Release] {kind} unavailable: {type(error).__name__}")
        return {"verified": False, "version": None, "reason": type(error).__name__}
