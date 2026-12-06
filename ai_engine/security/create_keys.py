"""Generate an Ed25519 signing key pair in an operator-selected directory."""
import argparse
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    private_path = args.directory / "private.pem"
    public_path = args.directory / "public.pem"
    if private_path.exists() or public_path.exists():
        parser.error("Key files already exist")
    key = Ed25519PrivateKey.generate()
    with private_path.open("xb") as output:
        output.write(key.private_bytes(serialization.Encoding.PEM,
                     serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    private_path.chmod(0o600)
    with public_path.open("xb") as output:
        output.write(key.public_key().public_bytes(serialization.Encoding.PEM,
                     serialization.PublicFormat.SubjectPublicKeyInfo))
    print("Created private.pem and public.pem. Restrict directory access to the service operator.")


if __name__ == "__main__":
    main()
