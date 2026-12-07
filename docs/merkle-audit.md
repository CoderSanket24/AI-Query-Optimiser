# Merkle audit log

The middleware records query receipt, monitor decisions, execution authorization and completion, feedback outcomes, and administrator approval requests and completions. Events include request identifiers and SHA-256 query fingerprints. Raw SQL is excluded from this audit store. Existing application console logging has its own behavior.

## Enable auditing

Use the project's Python environment with `cryptography` installed. Generate dedicated keys in a protected directory outside Git.

```powershell
python tools/audit_verify.py keys --directory C:\JoinSenseSecrets\audit
$env:JOINSENSE_AUDIT_PRIVATE_KEY='C:\JoinSenseSecrets\audit\audit-private.pem'
$env:JOINSENSE_AUDIT_PUBLIC_KEY='C:\JoinSenseSecrets\audit\audit-public.pem'
$env:JOINSENSE_AUDIT_DIR='C:\JoinSenseData\audit'
```

Start the middleware using its usual command in that environment. An empty `JOINSENSE_AUDIT_DIR` disables auditing. Key files must be readable only by the appropriate service or administrator. The existing `JOINSENSE_ADMIN_TOKEN` must contain at least 32 characters to export snapshots.

```powershell
$headers = @{Authorization="Bearer $env:JOINSENSE_ADMIN_TOKEN"}
Invoke-RestMethod http://localhost:8080/api/security/query-monitor/audit -Headers $headers |
    ConvertTo-Json -Depth 10 | Set-Content -Encoding utf8 trusted.json
python tools/audit_verify.py verify --snapshot trusted.json --public-key C:\JoinSenseSecrets\audit\audit-public.pem
```

Retain `trusted.json` and the pinned public key under independent backend permissions. Export later snapshots to a different file, then verify against the earlier trusted copy.

```powershell
python tools/audit_verify.py verify --snapshot current.json --public-key C:\JoinSenseSecrets\audit\audit-public.pem --trusted trusted.json
```

Verification checks the Ed25519 signature, record count, and SHA-256 Merkle root. Comparing the authenticated earlier records with the new prefix detects edits, missing positions, reordering and rollback. A valid extension retains the complete earlier prefix. This implementation uses full snapshots for extension verification. The Python module also provides inclusion-proof generation and checks all proof paths in the demonstration.

## Guide demonstration

```powershell
python tools/audit_verify.py demo
```

The demonstration creates temporary in-memory records and keys. It verifies the original history, changes record 3, deletes it, reorders events, rebuilds an unsigned root, restores an older valid checkpoint, and appends a legitimate event. Each scenario prints its observed result and asserts the expected outcome. A deletion may shift subsequent positions, so the verifier reports all differing or missing positions. It identifies changed record contents when a trusted snapshot is retained. Attribution to a person requires independently protected system access logs.

For a demonstration with actual queries, enable auditing, execute queries, export `trusted.json`, copy it to `current.json`, change one string in its `records` array, and run the verification command above. Restore the demo copy before testing another scenario.

## Persistence and trust boundaries

The service holds an exclusive directory lock and serializes concurrent appends. Every append verifies the previous snapshot, signs the new checkpoint with a dedicated Ed25519 key, flushes a temporary file and atomically replaces the snapshot. A pending file from an interrupted write is ignored when a valid committed snapshot exists. Corrupt committed snapshots fail verification and startup. Recovery uses a verified retained snapshot while the service is stopped.

Checkpoint signatures authenticate the UTF-8 checkpoint string, including its `joinsense-audit-v1` domain, size and root. Tree hashes use a zero-byte leaf prefix, a one-byte internal-node prefix, and the largest-power-of-two split for non-power-of-two trees. Event strings are hashed as stored.

An attacker who controls both the signing key and every trusted backend checkpoint can replace history. Retaining checkpoints independently is a deployment responsibility. Events after the most recent retained checkpoint have weaker rollback coverage. Audit hashes authenticate recorded history, while correctness of the original event depends on the middleware at recording time.

This initial implementation reads and rewrites the complete snapshot for each event, with linear work and storage per update. Benchmark overhead before enabling it for large histories or high traffic. A later indexed append-only store can retain the same verification format. Audit write failure stops further request processing, and a failure after database execution may return an error even though the SELECT already completed. Approval request and completion events are separate because approval persistence and audit persistence use different stores.
