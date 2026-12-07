package com.aioptimizer.middleware.controller;

import com.aioptimizer.middleware.security.MerkleAudit;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
public class AuditFailureHandler {
    @ExceptionHandler(MerkleAudit.AuditFailure.class)
    public ResponseEntity<String> unavailable(MerkleAudit.AuditFailure failure) {
        return ResponseEntity.status(503).body("Audit persistence or verification failed");
    }
}
