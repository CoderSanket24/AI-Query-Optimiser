package com.aioptimizer.middleware.service;

import tools.jackson.databind.json.JsonMapper;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.sql.Connection;
import java.sql.SQLException;
import java.util.HexFormat;
import java.util.List;

/** Offline evidence for one exact statement, proposed order and pair of PostgreSQL plans. */
record PlanProfile(String key, String measuredAt, Plans plans, int timeoutMs, List<Pair> pairs,
                   Long suspendedAfterMs) {
    static final JsonMapper JSON = JsonMapper.builder().build();
    static final int REQUIRED_PAIRS = 4; // three calibration pairs plus one confirmation
    private static final double MAX_FRACTION = 0.90;

    // A cancelled statement has no execution time. Never synthesize one from the timeout.
    record Timing(Double executionMs, boolean timedOut) {
        boolean completed() {
            return !timedOut && executionMs != null && Double.isFinite(executionMs) && executionMs > 0;
        }
    }

    record Pair(boolean candidateFirst, Timing postgres, Timing candidate) {
        boolean faster(int timeoutMs) {
            if (!candidate.completed() || candidate.executionMs >= timeoutMs) return false;
            if (postgres.timedOut && postgres.executionMs == null) {
                // Deadline recovery needs more headroom than an ordinary measured win.
                return candidate.executionMs <= 0.8 * timeoutMs;
            }
            return postgres.completed() && postgres.executionMs < timeoutMs
                    && candidate.executionMs <= MAX_FRACTION * postgres.executionMs;
        }
    }

    boolean qualifies() {
        if (suspendedAfterMs != null || timeoutMs != QueryTelemetryService.STATEMENT_TIMEOUT_MS
                || pairs.size() != REQUIRED_PAIRS || !plans.changed()) return false;
        for (int i = 0; i < pairs.size(); i++) {
            Pair pair = pairs.get(i);
            if (pair.candidateFirst != (i % 2 == 1) || !pair.faster(timeoutMs)) return false;
        }
        return true;
    }

    // Live telemetry measures the whole JDBC call. Allow a margin over the slowest
    // observed default execution before suspending, and suspend immediately on failure.
    boolean shouldSuspend(long callMs) {
        double upper = pairs.stream().map(Pair::postgres)
                .mapToDouble(t -> t.timedOut ? timeoutMs : t.executionMs).max().orElseThrow();
        return callMs < 0 || callMs > upper * 1.25 + 5;
    }

    /** The two plans include row estimates, physical operators, relation names and costs. */
    record Plans(String environment, String original, String hinted, double costRatio) {
        boolean changed() { return !original.equals(hinted); }
    }

    @FunctionalInterface
    interface Probe {
        String query(String sql) throws Exception;
    }

    static String jdbc(Connection db, String sql, int seconds) throws SQLException {
        try (var statement = db.createStatement()) {
            if (seconds > 0) statement.setQueryTimeout(seconds);
            try (var result = statement.executeQuery(sql)) {
                if (!result.next()) throw new SQLException("Missing query result");
                return result.getString(1);
            }
        }
    }

    // Recalibrate after ANALYZE, even when a rounded estimate in EXPLAIN stays the same.
    // Use epoch seconds so different client time zones do not invalidate a profile.
    private static final String ENVIRONMENT = """
        SELECT json_build_array(current_database(), current_user, current_schemas(false),
          current_setting('server_version_num'), current_setting('work_mem'),
          current_setting('jit'), current_setting('max_parallel_workers_per_gather'),
          current_setting('synchronize_seqscans'), current_setting('pg_hint_plan.enable_hint', true),
          (SELECT json_agg(json_build_array(s.relid, c.relfilenode, c.reltuples, c.relpages,
                     extract(epoch FROM s.last_analyze), extract(epoch FROM s.last_autoanalyze))
                     ORDER BY s.relid)
             FROM pg_stat_user_tables s JOIN pg_class c ON c.oid = s.relid
            WHERE s.schemaname !~ '^pg_temp_'))::text
        """;

    record Estimate(String hash, double cost) {}
    static final String EXPLAIN = "EXPLAIN (FORMAT JSON, VERBOSE) ";

    static Estimate estimate(Probe db, String sql) throws Exception {
        return estimate(db, sql, null);
    }

    static Estimate estimate(Probe db, String sql, java.util.Map<String,Double> scanRows) throws Exception {
        var plan = JSON.readTree(db.query(EXPLAIN + sql)).get(0).get("Plan");
        if (scanRows != null) BeamSearch.scanRows(plan, scanRows);
        double cost = plan.get("Total Cost").asDouble();
        if (!(cost > 0 && Double.isFinite(cost))) throw new IllegalStateException("Invalid planner cost");
        return new Estimate(digest(plan.toString()), cost);
    }

    static Plans inspect(Probe db, String sql, String hint) throws Exception {
        return inspect(db, sql, hint, null);
    }

    static Plans inspect(Probe db, String sql, String hint, java.util.Map<String, Double> scans) throws Exception {
        String environment = digest(db.query(ENVIRONMENT).strip());
        var original = estimate(db, sql);
        var candidate = estimate(db, hint, scans);
        double ratio = candidate.cost / original.cost;
        if (!Double.isFinite(ratio)) throw new IllegalStateException("Invalid planner cost ratio");
        return new Plans(environment, original.hash, candidate.hash, ratio);
    }

    static String key(String sql, String hint) {
        // Preserve every literal, including whitespace inside strings.
        return digest(sql.strip() + "\0" + hint.strip());
    }

    private static String digest(String value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    static PlanProfile read(Path directory, String key) throws Exception {
        Path file = directory.resolve(key + ".json");
        if (!Files.exists(file)) return null;
        var profile = JSON.readValue(Files.readString(file), PlanProfile.class);
        if (!key.equals(profile.key)) throw new IllegalArgumentException("Mismatched profile key");
        return profile;
    }

    void save(Path directory) throws Exception {
        writeAtomically(directory, key + ".json", JSON.writerWithDefaultPrettyPrinter().writeValueAsString(this));
    }

    static void writeAtomically(Path directory, String file, String value) throws Exception {
        Files.createDirectories(directory);
        Path tmp = Files.createTempFile(directory, "profile-", ".tmp");
        try {
            Files.writeString(tmp, value);
            Files.move(tmp, directory.resolve(file),
                    StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(tmp);
        }
    }
}
