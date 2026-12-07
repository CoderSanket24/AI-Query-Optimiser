package com.aioptimizer.middleware.security;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import static org.junit.jupiter.api.Assertions.*;

class MerkleAuditTest {
    @TempDir Path directory;
    private MerkleAudit open() throws Exception {
        Path privateFile = directory.resolve("private.pem"), publicFile = directory.resolve("public.pem");
        if (!Files.exists(privateFile)) {
            var keys = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
            Files.writeString(privateFile, Base64.getEncoder().encodeToString(keys.getPrivate().getEncoded()));
            Files.writeString(publicFile, Base64.getEncoder().encodeToString(keys.getPublic().getEncoded()));
        }
        return new MerkleAudit(directory.resolve("log").toString(), privateFile.toString(), publicFile.toString());
    }
    @Test void persistsConcurrentEventsAndRecoversAfterRestart() throws Exception {
        try (var audit = open(); var workers = java.util.concurrent.Executors.newFixedThreadPool(4)) {
            var tasks = new ArrayList<java.util.concurrent.Future<?>>();
            for (int i = 0; i < 24; i++) tasks.add(workers.submit(() -> audit.append("test", Map.of("allowed", true))));
            for (var task : tasks) task.get();
            assertEquals(24, audit.export().records().size());
            assertThrows(Exception.class, this::open);
        }
        Files.writeString(directory.resolve("log/audit.pending"), "interrupted write");
        try (var audit = open()) {
            assertEquals(24, audit.export().records().size());
            audit.append("restart", Map.of());
            assertEquals(25, audit.export().records().size());
        }
    }
    @Test void detectsEditsBeforeExportAndAppendAndOnRestart() throws Exception {
        try (var audit = open()) {
            audit.append("blocked", Map.of());
            Path log = directory.resolve("log/audit.json");
            Files.writeString(log, Files.readString(log).replace("blocked", "allowed"));
            assertThrows(MerkleAudit.AuditFailure.class, audit::export);
            assertThrows(MerkleAudit.AuditFailure.class, () -> audit.append("next", Map.of()));
        }
        assertThrows(SecurityException.class, this::open);
    }
    @Test void rootUsesDomainSeparatedHashesAndOrderedLeaves() {
        assertEquals("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", HexFormat.of().formatHex(MerkleAudit.root(List.of())));
        assertFalse(Arrays.equals(MerkleAudit.root(List.of("a", "b")), MerkleAudit.root(List.of("b", "a"))));
    }
    @Test void recordsRealControllerDenialAndExportsForIndependentVerification() throws Exception {
        try (var audit = open()) {
            var controller = new com.aioptimizer.middleware.controller.QueryController(
                null, new AstFirewall(), null, null, null, null);
            org.springframework.test.util.ReflectionTestUtils.setField(controller, "audit", audit);
            assertEquals(403, controller.executeQuery(Map.of("query", "DROP TABLE title")).getStatusCode().value());
            var snapshot = audit.export();
            assertEquals(2, snapshot.records().size());
            assertTrue(snapshot.records().getLast().contains("query_denied"));
            assertFalse(snapshot.records().getFirst().contains("DROP TABLE"));
            Path output = Path.of("target/audit-fixture");
            Files.createDirectories(output);
            Files.writeString(output.resolve("snapshot.json"), tools.jackson.databind.json.JsonMapper.builder().build().writeValueAsString(snapshot));
            Files.writeString(output.resolve("public.pem"), "-----BEGIN PUBLIC KEY-----\n"
                + Files.readString(directory.resolve("public.pem")) + "\n-----END PUBLIC KEY-----\n");
        }
    }
}
