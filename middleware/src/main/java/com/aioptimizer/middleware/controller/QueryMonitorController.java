package com.aioptimizer.middleware.controller;

import com.aioptimizer.middleware.security.QueryMonitor;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
@RequestMapping("/api/security/query-monitor")
public class QueryMonitorController {
    private final QueryMonitor monitor;
    private final String token;
    @org.springframework.beans.factory.annotation.Autowired
    private com.aioptimizer.middleware.security.MerkleAudit audit;

    @GetMapping("/audit")
    public Object audit(@RequestHeader(value="Authorization", required=false) String authorization) {
        authenticate(authorization);
        return audit.export();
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
