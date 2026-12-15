package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.config.GuardProperties;
import com.aioptimizer.middleware.security.JoinHintPolicy;
import net.sf.jsqlparser.parser.CCJSqlParserUtil;
import net.sf.jsqlparser.statement.select.Select;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.TimeZone;

import static com.aioptimizer.middleware.service.PlanProfile.*;

/** Operator-only, read-only calibration. No candidate trials run on the application request path. */
public final class PlanProfiler {
    private static final int CAP = QueryTelemetryService.STATEMENT_TIMEOUT_MS;
    record Proposal(String query, List<String> chosen_order) {}

    public static void main(String[] args) throws Exception {
        List<String> options = Arrays.stream(args).skip(2).toList();
        if (args.length < 2 || !List.of("--docker", "--check").containsAll(options)) {
            throw new IllegalArgumentException("Expected proposals.json profile-directory [--docker] [--check]");
        }
        TimeZone.setDefault(TimeZone.getTimeZone("UTC"));
        var proposals = JSON.readValue(Files.readString(Path.of(args[0])), Proposal[].class);
        Path dir = Path.of(args[1]);
        boolean check = options.contains("--check");
        if (options.contains("--docker")) {
            for (Proposal proposal : proposals) run(PlanProfiler::docker, dir, proposal, check);
        } else {
            try (Connection db = DriverManager.getConnection(
                    System.getenv().getOrDefault("DB_URL", "jdbc:postgresql://localhost:5432/ai_optimizer"),
                    System.getenv().getOrDefault("DB_USERNAME", "postgres"), System.getenv("DB_PASSWORD"))) {
                try (var stmt = db.createStatement()) {
                    stmt.execute("SET default_transaction_read_only = on");
                    stmt.execute("SET statement_timeout = " + CAP);
                }
                for (Proposal proposal : proposals) run(sql -> jdbc(db, sql, 0), dir, proposal, check);
            }
        }
    }

    private static void run(Probe db, Path dir, Proposal proposal, boolean check) throws Exception {
        String sql = proposal.query.strip();
        var statements = CCJSqlParserUtil.parseStatements(sql).getStatements();
        if (statements.size() != 1 || !(statements.getFirst() instanceof Select)) {
            throw new IllegalArgumentException("Expected one read-only SELECT");
        }
        var aliases = new QueryFeatureExtractor().extractTables(sql);
        String hint = JoinHintPolicy.build(sql, aliases, proposal.chosen_order, true);
        String key = key(sql, hint);
        if (!check) calibrate(db, dir, sql, hint, key);
        var props = new GuardProperties();
        props.setProfileDirectory(dir.toString());
        var decision = new PlanCostGuard(null, props).measured(sql, hint, () -> inspect(db, sql, hint));
        System.out.printf("%s %s (%d pairs)%n", key, decision.reason(), decision.measuredPairs());
    }

    private static void calibrate(Probe db, Path dir, String sql, String hint, String key) throws Exception {
        var pairs = new ArrayList<Pair>();
        Plans plans = inspect(db, sql, hint);
        System.out.printf("%s cost ratio %.4f%n", key, plans.costRatio());
        var profile = new PlanProfile(key, Instant.now().toString(), plans, CAP, pairs, null);
        // A partial, failed or interrupted calibration must never authorize a hint.
        profile.save(dir);
        if (!plans.changed()) {
            System.out.println("Unchanged plan, keep PostgreSQL");
            return;
        }
        for (int i = 0; i < REQUIRED_PAIRS; i++) {
            boolean candidateFirst = i % 2 == 1;
            Timing first = measure(db, candidateFirst ? hint : sql);
            Timing second = measure(db, candidateFirst ? sql : hint);
            Pair pair = candidateFirst ? new Pair(true, second, first) : new Pair(false, first, second);
            System.out.printf("Pair %d postgres=%s candidate=%s%n", i + 1, pair.postgres(), pair.candidate());
            if (!plans.equals(inspect(db, sql, hint))) {
                System.out.println("Plans or statistics changed, repeat calibration");
                return;
            }
            pairs.add(pair);
            profile.save(dir);
            if (!pair.faster(CAP)) break;
        }
    }

    private static Timing measure(Probe db, String sql) throws Exception {
        try {
            String result = db.query("EXPLAIN (ANALYZE, FORMAT JSON) " + sql);
            double ms = JSON.readTree(result).get(0).get("Execution Time").asDouble();
            if (!Double.isFinite(ms) || ms <= 0) throw new IllegalStateException("Invalid execution time");
            return new Timing(ms, false);
        } catch (SQLException e) {
            if (!"57014".equals(e.getSQLState()) || !e.getMessage().contains("statement timeout")) throw e;
            return new Timing(null, true);
        }
    }

    // For local experiments when the Docker database isn't the host's port 5432 instance.
    private static String docker(String sql) throws Exception {
        var process = new ProcessBuilder("docker", "exec", "-e",
                "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=" + CAP,
                "ai_optimizer_db", "psql", "-XAtq", "-U", "postgres", "-d", "ai_optimizer",
                "-v", "ON_ERROR_STOP=1", "-c", sql).redirectErrorStream(true).start();
        String value = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8).strip();
        if (process.waitFor() != 0) {
            if (value.startsWith("ERROR:  canceling statement due to statement timeout")) {
                throw new SQLException("statement timeout", "57014");
            }
            throw new SQLException("Docker psql failed: " + value);
        }
        return value;
    }
}
