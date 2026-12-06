"""Offline release publisher. The serving process needs only the public key."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def publish(source, directory, kind, version, private_key):
    if version < 1 or kind not in {"optimizer", "forest"}:
        raise ValueError("Invalid release identity")
    key = load_pem_private_key(Path(private_key).read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Ed25519 private key required")
    artifact = Path(source).read_bytes()
    manifest = json.dumps({"kind": kind, "version": version,
        "sha256": hashlib.sha256(artifact).hexdigest()}, sort_keys=True).encode()
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    files = {kind + ".bin": artifact, kind + ".json": manifest,
             kind + ".sig": base64.b64encode(key.sign(b"joinsense-release-v1\n" + manifest))}
    if any((directory / name).exists() for name in files):
        raise ValueError("Publish into a fresh release directory")
    for name, data in files.items():
        with (directory / name).open("xb") as output:
            output.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["optimizer", "forest"])
    parser.add_argument("source")
    parser.add_argument("directory")
    parser.add_argument("--version", required=True, type=int)
    parser.add_argument("--key", required=True)
    args = parser.parse_args()
    publish(args.source, args.directory, args.kind, args.version, args.key)
