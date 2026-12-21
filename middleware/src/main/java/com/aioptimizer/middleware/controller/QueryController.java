package com.aioptimizer.middleware.controller;

import com.aioptimizer.middleware.security.AstFirewall;
import com.aioptimizer.middleware.security.ExecutionReceiptSigner;
import com.aioptimizer.middleware.security.QueryMonitor;
import tools.jackson.databind.json.JsonMapper;
import org.springframework.beans.factory.annotation.Autowired;
import com.aioptimizer.middleware.security.JoinHintPolicy;
import com.aioptimizer.middleware.service.CarbonEstimator;
import com.aioptimizer.middleware.service.FilterEstimator;
import com.aioptimizer.middleware.service.PlanCostGuard;
import com.aioptimizer.middleware.service.QueryFeatureExtractor;
import com.aioptimizer.middleware.service.QueryTelemetryService;
import com.aioptimizer.middleware.model.CarbonResult;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

@RestController
@RequestMapping("api/query")
public class QueryController {

    private QueryTelemetryService queryTelemetryService;
    private AstFirewall           astFirewall;
    private QueryFeatureExtractor extractor;
    private CarbonEstimator       carbonEstimator;
    private FilterEstimator       filterEstimator;
    private PlanCostGuard         planCostGuard;

    @Autowired
    private ExecutionReceiptSigner receiptSigner;
    @Autowired
    private QueryMonitor queryMonitor;
    @Autowired
    private com.aioptimizer.middleware.security.MerkleAudit audit;

    private void recordAudit(String type, Map<String, ?> data) {
        if (audit != null) audit.append(type, data);
    }

    private final JsonMapper receiptJson = JsonMapper.builder().build();

    private final RestTemplate restTemplate = new RestTemplate();

    public QueryController(QueryTelemetryService queryTelemetryService,
                           AstFirewall astFirewall,
                           QueryFeatureExtractor extractor,
                           CarbonEstimator carbonEstimator,
                           FilterEstimator filterEstimator,
                           PlanCostGuard planCostGuard) {
        this.queryTelemetryService = queryTelemetryService;
        this.astFirewall           = astFirewall;
        this.extractor             = extractor;
        this.carbonEstimator       = carbonEstimator;
        this.filterEstimator      = filterEstimator;
        this.planCostGuard        = planCostGuard;
    }

    @PostMapping("/execute")
    public ResponseEntity<?> executeQuery(@RequestBody Map<String, String> payload) {
        String requestId = java.util.UUID.randomUUID().toString();
        long _totalStart = System.nanoTime();
        try {
            if (payload == null || !payload.containsKey("query")) {
                return ResponseEntity.badRequest().body("ERROR: JSON body must contain a 'query' key.");
            }

            String sql = payload.get("query");
            String mode = payload.getOrDefault("mode", "optimized");
            if (!"optimized".equals(mode) && !"postgres".equals(mode)) {
                return ResponseEntity.badRequest().body("Expected mode optimized or postgres.");
            }

            if (sql == null || sql.trim().isEmpty()) {
                return ResponseEntity.badRequest().body("ERROR: SQL query cannot be empty.");
            }

            recordAudit("query_received", Map.of("request_id", requestId, "query_hash",
                com.aioptimizer.middleware.security.MerkleAudit.fingerprint(sql)));

            // Step 3: Firewall check on the ORIGINAL SQL
            System.out.println("3. Sending to Firewall...");
            long _fw0 = System.nanoTime();
            sql = astFirewall.prepareQuery(sql);
            double firewallMs = (System.nanoTime() - _fw0) / 1e6;
            if (queryMonitor != null) {
                var admission = queryMonitor.inspect(sql);
                recordAudit("monitor_decision", Map.of("request_id", requestId,
                    "state", admission.state(), "allowed", admission.allowed()));
                if (!admission.allowed()) {
                    return ResponseEntity.status(429)
                        .header("Retry-After", Long.toString(admission.retryAfterSeconds()))
                        .body(Map.of("status", "throttled", "profile_id", admission.profileId(),
                            "retry_after_seconds", admission.retryAfterSeconds()));
                }
            }

            if ("postgres".equals(mode)) {
                recordAudit("execution_authorized", Map.of("request_id", requestId,
                    "hint_applied", false, "plan_source", mode,
                    "executed_query_hash", com.aioptimizer.middleware.security.MerkleAudit.fingerprint(sql)));
                var metrics = queryTelemetryService.executeAndTrack(sql);
                recordAudit("execution_completed", Map.of("request_id", requestId,
                    "exec_time_ms", metrics.execTimeMs, "status", metrics.status));
                Map<String, Object> body = new HashMap<>();
                body.put("hint_applied", false);
                body.put("plan_source", mode);
                body.put("executed_sql", sql);
                body.put("audit_request_id", requestId);
                Map<String, Object> breakdown = databaseTimings(metrics);
                breakdown.put("firewall_ms", firewallMs);
                return resultResponse(body, mode, metrics, carbonEstimator.estimate(metrics), breakdown, _totalStart);
            }

            // Step 4: Extract alias→realName pairs AND join edges from AST.
            //   alias    = identifier pg_hint_plan sees in the SQL  (used for hints)
            //   realName = physical table name                       (used for schema stats)
            //   edges    = list of "leftAlias,rightAlias" strings   (join graph for Python)
            System.out.println("4. Firewall passed! Extracting table refs and join edges...");
            long _ex0 = System.nanoTime();
            QueryFeatureExtractor.ExtractionResult extraction = extractor.extract(sql);
            double extractMs = (System.nanoTime() - _ex0) / 1e6;

            List<String> aliases   = extraction.tableRefs.stream()
                                                          .map(r -> r.alias)
                                                          .collect(Collectors.toList());
            List<String> realNames = extraction.tableRefs.stream()
                                                          .map(r -> r.realName)
                                                          .collect(Collectors.toList());

            // Encode each join edge as "leftAlias,rightAlias" for Python
            List<String> joinConditions = extraction.joinEdges.stream()
                                                              .map(e -> e.leftAlias + "," + e.rightAlias)
                                                              .collect(Collectors.toList());

            System.out.println("Aliases        : " + aliases);
            System.out.println("RealNames      : " + realNames);
            System.out.println("Join edges     : " + joinConditions);

            // Estimate alias-local filtered rows before /optimize. The estimator
            // holds one borrowed connection and omits unsafe or failed aliases.
            long _fe0 = System.nanoTime();
            Map<String, Double> filteredRows = filterEstimator.estimate(sql, extraction.tableRefs);
            double filterEstimateMs = (System.nanoTime() - _fe0) / 1e6;
            if (!filteredRows.isEmpty()) {
                System.out.println("Filtered rows  : " + filteredRows);
            }

            // Step 4b: Alias whitelist — every alias must match ^[A-Za-z_][A-Za-z0-9_]*$.
            // A quoted alias like `*/ ; DROP TABLE` could escape the pg_hint_plan comment
            // and inject SQL into the executed string.  Flag unsafe aliases and tell Python
            // to run the query unhinted.
            boolean aliasesAreSafe = aliases.stream().allMatch(JoinHintPolicy::safeAlias);
            if (!aliasesAreSafe) {
                List<String> unsafe = aliases.stream()
                                             .filter(a -> !JoinHintPolicy.safeAlias(a))
                                             .collect(Collectors.toList());
                System.out.println("[SECURITY] Unsafe aliases detected: " + unsafe
                    + " — query will run unhinted.");
            }

            // Step 5: Ask AI engine to optimise join order.
            //   tables          → aliases  (Python builds hint with these identifiers)
            //   real_names      → realNames (Python fetches schema stats with these)
            //   join_conditions → edge list (Python graph-aware sampler)
            //   aliases_safe    → false means Python must NOT emit a hint
            Map<String, Object> pythonPayload = new HashMap<>();
            pythonPayload.put("tables",          aliases);
            pythonPayload.put("real_names",      realNames);
            pythonPayload.put("join_conditions", joinConditions);
            pythonPayload.put("original_sql",    sql);
            pythonPayload.put("aliases_safe",    aliasesAreSafe);
            if (!filteredRows.isEmpty()) {
                pythonPayload.put("filtered_rows", filteredRows);
            }

            String pythonAiUrl = "http://localhost:8000/optimize";
            long _oh0 = System.nanoTime();
            ResponseEntity<Map> aiResponse = restTemplate.postForEntity(pythonAiUrl, pythonPayload, Map.class);
            double optimizeHttpMs = (System.nanoTime() - _oh0) / 1e6;

            List<String> chosenOrder  = (List<String>) aiResponse.getBody().get("chosen_order");
            boolean proposedHintApplied = Boolean.TRUE.equals(aiResponse.getBody().get("hint_applied"));
            String proposedSql = JoinHintPolicy.build(sql, aliases, chosenOrder, proposedHintApplied);

            long _guard0 = System.nanoTime();
            var selection = planCostGuard.select(sql, extraction, chosenOrder, proposedHintApplied);
            PlanCostGuard.Decision guardDecision = selection.decision();
            double guardMs = (System.nanoTime() - _guard0) / 1e6;
            boolean hintVetoed = proposedHintApplied && guardDecision.vetoed();
            boolean hintApplied = selection.applied();
            Double costRatio = guardDecision.costRatio();
            String executedSql = selection.sql();
            String planSource = selection.alternate() ? "search" : hintApplied ? "ppo" : "postgres";
            if (hintVetoed) {
                System.out.println("Plan guard vetoed hint; ratio=" + costRatio
                    + " reason=" + guardDecision.reason());
            }

            // Extract query_id only — log_prob_old is stored server-side.
            Object  queryIdObj = aiResponse.getBody().get("query_id");
            Integer queryId    = (queryIdObj instanceof Number) ? ((Number) queryIdObj).intValue() : null;

            // Extract /optimize server timings (null-safe — absent on older server versions).
            Map<?, ?> optimizeTimings = null;
            Object otObj = aiResponse.getBody().get("server_timings_ms");
            if (otObj instanceof Map<?, ?>) {
                optimizeTimings = (Map<?, ?>) otObj;
            }

            recordAudit("execution_authorized", Map.of("request_id", requestId,
                "hint_applied", hintApplied, "guard_reason", guardDecision.reason(),
                "plan_source", planSource, "plan_method", selection.method(),
                "executed_query_hash", com.aioptimizer.middleware.security.MerkleAudit.fingerprint(executedSql)));

            // Step 6: Execute query under statement_timeout guard
            QueryTelemetryService.TelemetryResult metrics = queryTelemetryService.executeAndTrack(executedSql);
            boolean profileSuspended = planCostGuard.observe(guardDecision, metrics.execTimeMs);

            recordAudit("execution_completed", Map.of("request_id", requestId, "exec_time_ms", metrics.execTimeMs,
                "profile_suspended", profileSuspended, "status", metrics.status));

            System.out.println("Wait Time:    " + metrics.waitTimeMs  + " ms");
            System.out.println("Exec Time:    " + (metrics.execTimeMs == QueryTelemetryService.EXEC_TIME_MISSING
                                                    ? "TIMEOUT" : metrics.execTimeMs + " ms"));
            System.out.println("Total:        " + metrics.latencyMs   + " ms");
            System.out.println("Connections:  " + metrics.activeConnections);

            // Step 6b: Carbon emission estimate (third pillar).
            // Returns CarbonResult.unavailable() when the query was cancelled.
            CarbonResult carbon = carbonEstimator.estimate(metrics);
            System.out.printf("CO₂:          %.4f g  (energy: %.6f kWh)%n",
                              carbon.co2Grams, carbon.energyKwh);

            // Step 7: Send feedback — log_prob_old NOT forwarded (read from server-side store).
            // feedbackHttpMs and feedbackTimings declared outside the try so they are
            // accessible when building the breakdown map below.
            double  feedbackHttpMs = 0.0;
            Map<?, ?> feedbackTimings = null;
            try {
                Map<String, Object> feedbackPayload = new HashMap<>();
                feedbackPayload.put("execution_id", aiResponse.getBody().get("execution_id"));
                feedbackPayload.put("tables",             aliases);
                feedbackPayload.put("real_names",         realNames);
                feedbackPayload.put("chosen_order",       chosenOrder);
                feedbackPayload.put("latency_ms",         metrics.latencyMs);
                feedbackPayload.put("exec_time_ms",       metrics.execTimeMs);
                feedbackPayload.put("preview_only", metrics.resultSet != null && metrics.resultSet.truncated());
                feedbackPayload.put("wait_time_ms",       metrics.waitTimeMs);
                feedbackPayload.put("active_connections", metrics.activeConnections);
                // The receipt must match PPO's original action. Exclude substitutions
                // from training so PPO never receives credit for the search result.
                feedbackPayload.put("hint_vetoed",      selection.skipPolicyFeedback());
                if (costRatio != null) feedbackPayload.put("cost_ratio", costRatio);
                if (queryId != null) feedbackPayload.put("query_id", queryId);

                String feedbackUrl = "http://localhost:8000/feedback";
                long _fh0 = System.nanoTime();
                ResponseEntity<Map> feedbackResponse = restTemplate.postForEntity(feedbackUrl, receiptSigner.sign(receiptJson.writeValueAsBytes(feedbackPayload)), Map.class);
                feedbackHttpMs = (System.nanoTime() - _fh0) / 1e6;

                if (feedbackResponse.getBody() != null) {
                    Object ftObj = feedbackResponse.getBody().get("server_timings_ms");
                    if (ftObj instanceof Map<?, ?>) {
                        feedbackTimings = (Map<?, ?>) ftObj;
                    }
                }

                recordAudit("feedback_received", Map.of("request_id", requestId,
                    "anomaly_detected", Boolean.TRUE.equals(feedbackResponse.getBody().get("anomaly_detected"))));
                Object reward     = feedbackResponse.getBody().get("reward");
                Object bufferSize = feedbackResponse.getBody().get("buffer_size");
                Object batchFired = feedbackResponse.getBody().get("ppo_batch_fired");
                Object anomalyDet = feedbackResponse.getBody().get("anomaly_detected");
                System.out.println("PPO Reward: " + reward
                    + " | Buffer: " + bufferSize + "/1000"
                    + " | BatchFired: " + batchFired
                    + " | AnomalyDetected: " + anomalyDet);

            } catch (com.aioptimizer.middleware.security.MerkleAudit.AuditFailure auditFailure) {
                throw auditFailure;
            } catch (Exception feedbackEx) {
                recordAudit("feedback_failed", Map.of("request_id", requestId, "error_type", feedbackEx.getClass().getSimpleName()));
                System.out.println("Warning: Feedback failed: " + feedbackEx.getMessage());
            }

            // Step 8: Build latency_breakdown_ms — all Java-side stages, server timings
            // from /optimize and /feedback, and derived fields.
            double totalMs = (System.nanoTime() - _totalStart) / 1e6;

            // LinkedHashMap preserves insertion order in JSON for readability.
            Map<String, Object> breakdown = databaseTimings(metrics);

            // ── Java-side stages ──────────────────────────────────────────────
            breakdown.put("firewall_ms",           firewallMs);
            breakdown.put("extract_ms",            extractMs);
            breakdown.put("filter_estimate_ms",    filterEstimateMs);
            breakdown.put("guard_ms",              guardMs);
            breakdown.put("hint_vetoed",           hintVetoed);
            breakdown.put("cost_ratio",            costRatio);
            breakdown.put("optimize_http_ms",      optimizeHttpMs);
            breakdown.put("feedback_http_ms",      feedbackHttpMs);

            // ── /optimize server timings (prefixed "opt_") ────────────────────
            if (optimizeTimings != null) {
                for (Map.Entry<?, ?> e : optimizeTimings.entrySet()) {
                    breakdown.put("opt_" + e.getKey(), e.getValue());
                }
            }

            // ── /feedback server timings (prefixed "fb_") ─────────────────────
            if (feedbackTimings != null) {
                for (Map.Entry<?, ?> e : feedbackTimings.entrySet()) {
                    breakdown.put("fb_" + e.getKey(), e.getValue());
                }
            }

            // ── Derived fields ────────────────────────────────────────────────
            // unaccounted_ms = total - sum of all named stage timers.
            // Captures: JSON parsing, Spring overhead, response building, etc.
            double sumStages = firewallMs + extractMs + filterEstimateMs + guardMs + optimizeHttpMs
                + metrics.activeConnQueryMs + metrics.poolWaitMs
                + metrics.blksBeforeQueryMs + metrics.setTimeoutMs + metrics.jdbcMs()
                + metrics.blksAfterQueryMs + metrics.resetMs + feedbackHttpMs;
            breakdown.put("unaccounted_ms", totalMs - sumStages);

            // optimize_hop_overhead_ms = round-trip HTTP cost minus server processing time.
            if (optimizeTimings != null) {
                Object srvOptObj = optimizeTimings.get("optimize_total");
                if (srvOptObj instanceof Number) {
                    breakdown.put("optimize_hop_overhead_ms",
                        optimizeHttpMs - ((Number) srvOptObj).doubleValue());
                }
            }

            // feedback_hop_overhead_ms = same concept for /feedback.
            if (feedbackTimings != null) {
                Object srvFbObj = feedbackTimings.get("feedback_total");
                if (srvFbObj instanceof Number) {
                    breakdown.put("feedback_hop_overhead_ms",
                        feedbackHttpMs - ((Number) srvFbObj).doubleValue());
                }
            }

            // Step 9: Return enriched response (latency + carbon + breakdown fields)
            Map<String, Object> finalResponse = new HashMap<>(aiResponse.getBody());
            finalResponse.put("proposed_sql", proposedSql);
            finalResponse.put("optimized_query", executedSql);
            finalResponse.put("plan_method", selection.method());
            finalResponse.put("aliases_safe",          aliasesAreSafe);
            finalResponse.put("hint_applied",          hintApplied);
            finalResponse.put("plan_source",           planSource);
            finalResponse.put("executed_order",        selection.order());
            finalResponse.put("hint_vetoed",           hintVetoed);
            finalResponse.put("guard_reason",          guardDecision.reason());
            finalResponse.put("profile_pairs",         guardDecision.measuredPairs());
            finalResponse.put("profile_suspended",     profileSuspended);
            finalResponse.put("cost_ratio",            costRatio);
            finalResponse.put("guard_ms",              guardMs);
            finalResponse.put("filter_estimate_ms",    filterEstimateMs);
            finalResponse.put("executed_sql",          executedSql);
            finalResponse.put("audit_request_id", requestId);
            return resultResponse(finalResponse, mode, metrics, carbon, breakdown, _totalStart);

        } catch (com.aioptimizer.middleware.security.MerkleAudit.AuditFailure failure) {
            return ResponseEntity.status(503).body("Audit persistence or verification failed");
        } catch (SecurityException denied) {
            recordAudit("query_denied", Map.of("request_id", requestId));
            return ResponseEntity.status(403).body(denied.getMessage());
        } catch (Exception e) {
            return ResponseEntity.internalServerError().body("Query processing failed. Check the database and optimizer services.");
        }
    }

    private static Map<String, Object> databaseTimings(QueryTelemetryService.TelemetryResult m) {
        Map<String, Object> timings = new LinkedHashMap<>();
        timings.put("active_conn_query_ms", m.activeConnQueryMs);
        timings.put("pool_wait_ms", m.poolWaitMs);
        timings.put("blks_before_query_ms", m.blksBeforeQueryMs);
        timings.put("set_timeout_ms", m.setTimeoutMs);
        timings.put("execute_ms", m.executeMs);
        timings.put("fetch_ms", m.fetchMs);
        timings.put("blks_after_query_ms", m.blksAfterQueryMs);
        timings.put("reset_ms", m.resetMs);
        return timings;
    }

    private static ResponseEntity<?> resultResponse(Map<String, Object> body, String mode,
            QueryTelemetryService.TelemetryResult m, CarbonResult carbon, Map<String, Object> breakdown, long start) {
        body.put("request_mode", mode);
        body.put("query_status", m.status);
        body.put("result_set", m.resultSet);
        body.put("latency_ms", m.latencyMs);
        body.put("exec_time_ms", m.execTimeMs);
        body.put("wait_time_ms", m.waitTimeMs);
        body.put("active_connections", m.activeConnections);
        body.put("execute_ms", m.executeMs);
        body.put("fetch_ms", m.fetchMs);
        body.put("jdbc_ms", m.jdbcMs());
        body.put("co2_grams", carbon.co2Grams);
        body.put("energy_kwh", carbon.energyKwh);
        body.put("cpu_energy_kwh", carbon.cpuEnergyKwh);
        body.put("io_energy_kwh", carbon.ioEnergyKwh);
        body.put("latency_breakdown_ms", breakdown);
        double handlerMs = (System.nanoTime() - start) / 1e6;
        breakdown.put("total_ms", handlerMs);
        body.put("handler_ms", handlerMs);
        return ResponseEntity.ok().cacheControl(org.springframework.http.CacheControl.noStore()).body(body);
    }
}
