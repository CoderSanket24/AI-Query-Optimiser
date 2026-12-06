package com.aioptimizer.middleware.security;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.KeyFactory;
import java.security.Signature;
import java.security.spec.PKCS8EncodedKeySpec;
import java.util.Base64;
import org.springframework.stereotype.Component;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;

@Component
public class ExecutionReceiptSigner {
    @Value("${JOINSENSE_FEEDBACK_PRIVATE_KEY:}")
    private String keyPath;

    public HttpEntity<byte[]> sign(byte[] body) throws Exception {
        if (keyPath == null || keyPath.isBlank()) {
            throw new IllegalStateException("Feedback signing key is not configured");
        }
        String pem = Files.readString(Path.of(keyPath))
            .replace("-----BEGIN PRIVATE KEY-----", "")
            .replace("-----END PRIVATE KEY-----", "").replaceAll("\\s", "");
        var key = KeyFactory.getInstance("Ed25519").generatePrivate(
            new PKCS8EncodedKeySpec(Base64.getDecoder().decode(pem)));
        var signer = Signature.getInstance("Ed25519");
        signer.initSign(key);
        signer.update("joinsense-feedback-v1\n".getBytes(StandardCharsets.UTF_8));
        signer.update(body);
        var headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        headers.set("X-Execution-Signature", Base64.getEncoder().encodeToString(signer.sign()));
        return new HttpEntity<>(body, headers);
    }
}
