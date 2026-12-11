package com.aioptimizer.middleware.security;

import jakarta.annotation.PreDestroy;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import tools.jackson.databind.json.JsonMapper;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.*;
import java.security.spec.*;
import java.time.Instant;
import java.util.*;

/** Signed, atomically replaced Merkle snapshots. A retained external checkpoint detects rollback. */
@Service
public class MerkleAudit implements AutoCloseable {
    public static class AuditFailure extends RuntimeException {
        public AuditFailure(String message, Throwable cause) { super(message, cause); }
    }
    public record Checkpoint(String domain, long size, String root) {}
    public record Snapshot(String checkpoint, String signature, List<String> records) {}
    private final JsonMapper json = JsonMapper.builder().build();
    private final Path file;
    private final PrivateKey privateKey;
    private final PublicKey publicKey;
    private FileChannel lockChannel;
    private FileLock lock;

    public MerkleAudit(@Value("${JOINSENSE_AUDIT_DIR:}") String directory,
                       @Value("${JOINSENSE_AUDIT_PRIVATE_KEY:}") String privatePath,
                       @Value("${JOINSENSE_AUDIT_PUBLIC_KEY:}") String publicPath) throws Exception {
        if (directory.isBlank()) {
            file = null;
            privateKey = null;
            publicKey = null;
            return;
        }
        file = Path.of(directory).toAbsolutePath().resolve("audit.json");
        var factory = KeyFactory.getInstance("Ed25519");
        privateKey = factory.generatePrivate(new PKCS8EncodedKeySpec(pem(privatePath)));
        publicKey = factory.generatePublic(new X509EncodedKeySpec(pem(publicPath)));
        Files.createDirectories(file.getParent());
        boolean existingStore = Files.exists(file.resolveSibling("audit.lock"));
        try {
            lockChannel = FileChannel.open(file.resolveSibling("audit.lock"), StandardOpenOption.CREATE, StandardOpenOption.WRITE);
            lock = lockChannel.tryLock();
            if (lock == null) throw new IllegalStateException("Audit directory is already in use");
            if (Files.exists(file)) read();
            else {
                if (existingStore) throw new SecurityException("Missing committed audit snapshot; restore a trusted backup");
                save(List.of());
            }
        } catch (Exception failure) {
            close();
            throw failure;
        }
    }

    private static byte[] pem(String path) throws Exception {
        return Base64.getDecoder().decode(Files.readString(Path.of(path))
            .replaceAll("-----[^\\r\\n]+-----", "").replaceAll("\\s", ""));
    }

    public static String fingerprint(String value) {
        return HexFormat.of().formatHex(hash(value.getBytes(StandardCharsets.UTF_8)));
    }

    private static byte[] hash(byte[] value) {
        try { return MessageDigest.getInstance("SHA-256").digest(value); }
        catch (GeneralSecurityException error) { throw new IllegalStateException(error); }
    }

    public static byte[] root(List<String> records) {
        if (records.isEmpty()) return hash(new byte[0]);
        if (records.size() == 1) {
            byte[] data = records.getFirst().getBytes(StandardCharsets.UTF_8);
            return hash(ByteBuffer.allocate(data.length + 1).put((byte) 0).put(data).array());
        }
        int split = Integer.highestOneBit(records.size() - 1);
        return hash(ByteBuffer.allocate(65).put((byte) 1)
            .put(root(records.subList(0, split))).put(root(records.subList(split, records.size()))).array());
    }

    public synchronized void append(String type, Map<String, ?> data) {
        if (file == null) return;
        try {
            var records = new ArrayList<>(read().records());
            records.add(json.writeValueAsString(Map.of("sequence", records.size() + 1,
                "timestamp", Instant.now().toString(), "type", type, "data", data)));
            save(records);
        } catch (Exception error) {
            throw new AuditFailure("Audit persistence or integrity check failed", error);
        }
    }

    public synchronized Snapshot export() {
        if (file == null) throw new IllegalStateException("Configure JOINSENSE_AUDIT_DIR and audit keys");
        try { return read(); }
        catch (Exception error) { throw new AuditFailure("Audit verification failed", error); }
    }

    /** Verify an exported snapshot without changing the committed audit log. */
    public synchronized Checkpoint verifySnapshot(Snapshot snapshot) throws Exception {
        if (publicKey == null) throw new IllegalStateException("Configure audit keys before verification");
        if (snapshot == null) throw new IllegalArgumentException("A snapshot is required");
        verify(snapshot);
        return json.readValue(snapshot.checkpoint(), Checkpoint.class);
    }

    private Snapshot read() throws Exception {
        var snapshot = json.readValue(Files.readString(file), Snapshot.class);
        verify(snapshot);
        return snapshot;
    }

    private void verify(Snapshot snapshot) throws Exception {
        var verifier = Signature.getInstance("Ed25519");
        verifier.initVerify(publicKey);
        verifier.update(snapshot.checkpoint().getBytes(StandardCharsets.UTF_8));
        if (!verifier.verify(Base64.getDecoder().decode(snapshot.signature())))
            throw new SecurityException("Invalid audit checkpoint signature");
        var checkpoint = json.readValue(snapshot.checkpoint(), Checkpoint.class);
        if (!checkpoint.domain().equals("joinsense-audit-v1") || checkpoint.size() != snapshot.records().size()
                || !checkpoint.root().equals(HexFormat.of().formatHex(root(snapshot.records()))))
            throw new SecurityException("Audit records differ from signed checkpoint");
    }

    private void save(List<String> records) throws Exception {
        String checkpoint = json.writeValueAsString(new Checkpoint("joinsense-audit-v1", records.size(),
            HexFormat.of().formatHex(root(records))));
        var signer = Signature.getInstance("Ed25519");
        signer.initSign(privateKey);
        signer.update(checkpoint.getBytes(StandardCharsets.UTF_8));
        var snapshot = new Snapshot(checkpoint, Base64.getEncoder().encodeToString(signer.sign()), records);
        verify(snapshot);
        Path temporary = file.resolveSibling("audit.pending");
        byte[] encoded = json.writeValueAsBytes(snapshot);
        try (var channel = FileChannel.open(temporary, StandardOpenOption.CREATE,
                StandardOpenOption.TRUNCATE_EXISTING, StandardOpenOption.WRITE)) {
            var buffer = ByteBuffer.wrap(encoded);
            while (buffer.hasRemaining()) channel.write(buffer);
            channel.force(true);
        }
        Files.move(temporary, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    }

    @PreDestroy
    @Override public void close() throws Exception {
        if (lock != null && lock.isValid()) lock.release();
        if (lockChannel != null) lockChannel.close();
    }
}
