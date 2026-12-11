package com.aioptimizer.middleware.controller;

import com.aioptimizer.middleware.security.QueryMonitor;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/security/query-monitor")
public class QueryMonitorController {
    public record AuditVerification(
            com.aioptimizer.middleware.security.MerkleAudit.Snapshot candidate,
            com.aioptimizer.middleware.security.MerkleAudit.Snapshot trusted) {}

    private final QueryMonitor monitor;
    private final String token;
    @org.springframework.beans.factory.annotation.Autowired
    private com.aioptimizer.middleware.security.MerkleAudit audit;

    @GetMapping("/audit")
    public Object audit(@RequestHeader(value="Authorization", required=false) String authorization) {
        authenticate(authorization);
        return audit.export();
    }

    @PostMapping("/audit/verify")
    public ResponseEntity<Map<String, Object>> verifyAudit(
            @RequestHeader(value="Authorization", required=false) String authorization,
            @RequestBody AuditVerification request) {
        authenticate(authorization);
        if (request == null || request.candidate() == null || request.trusted() == null) {
            return ResponseEntity.badRequest().body(Map.of(
                "verified", false,
                "error", "Both a candidate snapshot and a trusted snapshot are required"));
        }
        try {
            var trustedCheckpoint = audit.verifySnapshot(request.trusted());
            var trustedRecords = request.trusted().records();
            var candidateRecords = request.candidate().records();
            var changedPositions = new java.util.ArrayList<Integer>();
            for (int index = 0; index < trustedRecords.size(); index++) {
                if (index >= candidateRecords.size()
                        || !java.util.Objects.equals(trustedRecords.get(index), candidateRecords.get(index))) {
                    changedPositions.add(index + 1);
                }
            }

            final com.aioptimizer.middleware.security.MerkleAudit.Checkpoint candidateCheckpoint;
            try {
                candidateCheckpoint = audit.verifySnapshot(request.candidate());
            } catch (Exception invalidCandidate) {
                return ResponseEntity.unprocessableEntity().body(Map.of(
                    "verified", false,
                    "error", invalidCandidate.getMessage() == null ? "Candidate snapshot is invalid" : invalidCandidate.getMessage(),
                    "changed_positions", changedPositions));
            }
            if (!changedPositions.isEmpty()) {
                return ResponseEntity.unprocessableEntity().body(Map.of(
                    "verified", false,
                    "error", "Candidate differs from the authenticated trusted history",
                    "changed_positions", changedPositions));
            }
            return ResponseEntity.ok(Map.of(
                "verified", true,
                "record_count", candidateCheckpoint.size(),
                "root", candidateCheckpoint.root(),
                "appended_records", Math.max(0, candidateCheckpoint.size() - trustedCheckpoint.size())));
        } catch (Exception error) {
            return ResponseEntity.unprocessableEntity().body(Map.of(
                "verified", false,
                "error", error.getMessage() == null ? "Trusted snapshot verification failed" : error.getMessage(),
                "changed_positions", java.util.List.of()));
        }
    }

    public QueryMonitorController(QueryMonitor monitor, @Value("${JOINSENSE_ADMIN_TOKEN:}") String token) {
        this.monitor = monitor;
        this.token = token;
    }

    private void authenticate(String authorization) {
        if (token.length() < 32) throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE,
            "Configure an administrator token with at least 32 characters");
        if (authorization == null || !MessageDigest.isEqual(("Bearer " + token).getBytes(StandardCharsets.UTF_8),
                authorization.getBytes(StandardCharsets.UTF_8)))
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "Administrator authentication required");
    }

    @GetMapping
    public Map<String, Object> status(@RequestHeader(value="Authorization", required=false) String authorization) {
        authenticate(authorization);
        return monitor.status();
    }

    @PostMapping("/{id}/approvals")
    public Map<String, String> approve(@RequestHeader(value="Authorization", required=false) String authorization,
            @PathVariable String id, @RequestBody QueryMonitor.Approval approval) {
        authenticate(authorization);
        try {
            audit.append("approval_requested", Map.of("profile_id", id, "approval", approval));
            monitor.approve(id, approval);
            audit.append("approval_completed", Map.of("profile_id", id, "approval", approval));
            return Map.of("status", "approved");
        } catch (IllegalArgumentException error) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, error.getMessage());
        }
    }
}
