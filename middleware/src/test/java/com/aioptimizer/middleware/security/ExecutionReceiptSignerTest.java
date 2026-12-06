package com.aioptimizer.middleware.security;

import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyPairGenerator;
import java.security.Signature;
import java.util.Base64;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.test.util.ReflectionTestUtils;
import static org.junit.jupiter.api.Assertions.*;

class ExecutionReceiptSignerTest {
    @TempDir Path directory;

    @Test void signsTheExactBodyWithDomainSeparation() throws Exception {
        var pair = KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
        var file = directory.resolve("private.pem");
        Files.writeString(file, "-----BEGIN PRIVATE KEY-----\n"
            + Base64.getEncoder().encodeToString(pair.getPrivate().getEncoded())
            + "\n-----END PRIVATE KEY-----");
        var signer = new ExecutionReceiptSigner();
        ReflectionTestUtils.setField(signer, "keyPath", file.toString());
        byte[] body = "{\"query_id\":42}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        var entity = signer.sign(body);
        assertArrayEquals(body, entity.getBody());
        var verifier = Signature.getInstance("Ed25519");
        verifier.initVerify(pair.getPublic());
        verifier.update("joinsense-feedback-v1\n".getBytes(java.nio.charset.StandardCharsets.UTF_8));
        verifier.update(body);
        assertTrue(verifier.verify(Base64.getDecoder().decode(entity.getHeaders().getFirst("X-Execution-Signature"))));
    }

    @Test void missingKeyPreventsUnsignedFeedback() {
        assertThrows(IllegalStateException.class, () -> new ExecutionReceiptSigner().sign(new byte[0]));
    }
}
