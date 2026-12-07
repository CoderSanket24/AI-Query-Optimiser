"""Independent Merkle audit verifier. Pin the public key and retain exports on the backend."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

def digest(value):
    return hashlib.sha256(value).digest()

def root(records):
    if not records:
        return digest(b'')
    if len(records) == 1:
        return digest(b'\x00' + records[0].encode('utf8'))
    split = 1 << ((len(records)-1).bit_length()-1)
    return digest(b'\x01' + root(records[:split]) + root(records[split:]))

def inclusion(records, index):
    if not 0 <= index < len(records):
        raise ValueError('Record index outside tree')
    if len(records) == 1:
        return []
    split = 1 << ((len(records)-1).bit_length()-1)
    if index < split:
        return inclusion(records[:split], index) + [('right', root(records[split:]).hex())]
    return inclusion(records[split:], index-split) + [('left', root(records[:split]).hex())]

def verify(snapshot, public_key):
    public_key.verify(base64.b64decode(snapshot['signature'], validate=True), snapshot['checkpoint'].encode('utf8'))
    checkpoint = json.loads(snapshot['checkpoint'])
    if checkpoint['domain'] != 'joinsense-audit-v1':
        raise ValueError('Unexpected checkpoint domain')
    if checkpoint['size'] != len(snapshot['records']) or checkpoint['root'] != root(snapshot['records']).hex():
        raise ValueError('Records differ from signed checkpoint')
    return checkpoint

def changed_records(current, trusted):
    return [index+1 for index, record in enumerate(trusted['records'])
            if index >= len(current['records']) or current['records'][index] != record]

def check(current, public_key, trusted=None):
    if trusted is not None:
        verify(trusted, public_key)
        changed = changed_records(current, trusted)
        if changed:
            raise ValueError(f'Changed or missing positions against trusted checkpoint: {changed}')
    return verify(current, public_key)

def signed(records, key):
    checkpoint = json.dumps(dict(domain='joinsense-audit-v1', size=len(records), root=root(records).hex()), separators=(',', ':'))
    return dict(checkpoint=checkpoint, signature=base64.b64encode(key.sign(checkpoint.encode())).decode(), records=records)

def demo():
    key = Ed25519PrivateKey.generate()
    records = [json.dumps(dict(sequence=i+1, decision=decision))
               for i, decision in enumerate(['allowed', 'allowed', 'blocked', 'approved'])]
    trusted = signed(records, key)
    cases = {'original': copy.deepcopy(trusted), 'edit record 3': copy.deepcopy(trusted),
             'delete record 3': copy.deepcopy(trusted), 'reorder': copy.deepcopy(trusted),
             'rebuild unsigned root': copy.deepcopy(trusted), 'rollback': signed(records[:2], key),
             'legitimate append': signed(records + ['new event'], key)}
    cases['edit record 3']['records'][2] = records[2].replace('blocked', 'allowed')
    del cases['delete record 3']['records'][2]
    cases['reorder']['records'].reverse()
    forged = cases['rebuild unsigned root']
    forged['records'][2] = 'forged'
    checkpoint = json.loads(forged['checkpoint'])
    checkpoint['root'] = root(forged['records']).hex()
    forged['checkpoint'] = json.dumps(checkpoint)
    for name, snapshot in cases.items():
        passed = True
        try:
            check(snapshot, key.public_key(), trusted)
            print(f'VERIFIED  {name}')
        except Exception as error:
            passed = False
            print(f'DETECTED  {name}  {type(error).__name__} {error}')
        assert passed == (name in ['original', 'legitimate append'])
    # Check proof ordering for odd and even tree sizes, including singleton trees.
    for size in range(1, 33):
        leaves = [str(i) for i in range(size)]
        for index in range(size):
            calculated = root([leaves[index]])
            for side, sibling in inclusion(leaves, index):
                sibling = bytes.fromhex(sibling)
                calculated = digest(b'\x01' + (sibling+calculated if side == 'left' else calculated+sibling))
            assert calculated == root(leaves)
    print('VERIFIED  inclusion proofs for all positions in tree sizes 1 through 32')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['keys', 'verify', 'demo'])
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--snapshot', type=Path)
    parser.add_argument('--public-key', type=Path)
    parser.add_argument('--trusted', type=Path)
    args = parser.parse_args()
    if args.command == 'demo':
        demo()
    elif args.command == 'keys':
        if args.directory is None:
            parser.error('--directory is required')
        args.directory.mkdir(parents=True, exist_ok=True)
        key = Ed25519PrivateKey.generate()
        # Exclusive creation prevents replacing a previously pinned key.
        with (args.directory/'audit-private.pem').open('xb') as stream:
            stream.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        with (args.directory/'audit-public.pem').open('xb') as stream:
            stream.write(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    else:
        if args.snapshot is None or args.public_key is None:
            parser.error('--snapshot and --public-key are required')
        key = serialization.load_pem_public_key(args.public_key.read_bytes())
        current = json.loads(args.snapshot.read_text(encoding='utf-8-sig'))
        trusted = json.loads(args.trusted.read_text(encoding='utf-8-sig')) if args.trusted else None
        try:
            print('VERIFIED', check(current, key, trusted))
        except Exception as error:
            print('VERIFICATION FAILED', type(error).__name__, str(error))
            raise SystemExit(1)

if __name__ == '__main__':
    main()
