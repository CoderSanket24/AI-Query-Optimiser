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
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.TimeZone;
import java.util.function.IntFunction;

import static com.aioptimizer.middleware.service.PlanProfile.*;

/** Operator-only, read-only calibration. No candidate trials run on the application request path. */
public final class PlanProfiler {
    private static final int CAP = QueryTelemetryService.STATEMENT_TIMEOUT_MS;
    private static final int SCREEN_MS = 3_000;
    record Proposal(String query, List<String> chosen_order, List<String> preferred_order) {
        Proposal(String query, List<String> chosen_order) {
            this(query, chosen_order, null);
        }
    }

    public static void main(String[] args) throws Exception {
        List<String> options = Arrays.stream(args).skip(2).toList();
        if (args.length < 2 || !List.of("--docker", "--check", "--rank", "--search", "--adaptive", "--beam", "--cardinality").containsAll(options)
                || options.stream().filter(o -> !o.equals("--docker")).count() > 1) {
            throw new IllegalArgumentException("Expected proposals.json profile-directory [--docker] [--check|--rank|--search|--adaptive|--beam|--cardinality]");
        }
        TimeZone.setDefault(TimeZone.getTimeZone("UTC"));
        var proposals = JSON.readValue(Files.readString(Path.of(args[0])), Proposal[].class);
        Path dir = Path.of(args[1]);
        if (options.contains("--docker")) {
            for (Proposal proposal : proposals) run(sql -> docker(sql, CAP), ms -> sql -> docker(sql, ms),
                    dir, proposal, options);
        } else {
            try (Connection db = DriverManager.getConnection(
                    System.getenv().getOrDefault("DB_URL", "jdbc:postgresql://localhost:5432/ai_optimizer"),
                    System.getenv().getOrDefault("DB_USERNAME", "postgres"), System.getenv("DB_PASSWORD"))) {
                try (var stmt = db.createStatement()) {
                    stmt.execute("SET default_transaction_read_only = on");
                    stmt.execute("SET statement_timeout = " + CAP);
                }
                IntFunction<Probe> screens = ms -> sql -> {
                    try (var stmt = db.createStatement()) {
                        stmt.execute("SET statement_timeout = " + ms);
                        try {
                            return jdbc(db, sql, 0);
                        } finally {
                            stmt.execute("SET statement_timeout = " + CAP);
                        }
                    }
                };
                for (Proposal proposal : proposals) run(sql -> jdbc(db, sql, 0), screens, dir, proposal, options);
            }
        }
    }

    static void run(Probe db, IntFunction<Probe> screens, Path dir, Proposal proposal, List<String> options) throws Exception {
        String sql = proposal.query.strip();
        var statements = CCJSqlParserUtil.parseStatements(sql).getStatements();
        if (statements.size() != 1 || !(statements.getFirst() instanceof Select)) {
            throw new IllegalArgumentException("Expected one read-only SELECT");
        }
        var graph = new QueryFeatureExtractor().extract(sql);
        var aliases = graph.tableRefs.stream().map(t -> t.alias).toList();
        String hint = JoinHintPolicy.measured(sql, aliases, proposal.chosen_order);
        String seed = key(sql, hint);
        if (options.contains("--rank")) {
            System.out.println(JSON.writeValueAsString(CandidateOrders.rank(db, sql, proposal.chosen_order)));
            return;
        }
        boolean beam = options.contains("--beam");
        if (options.contains("--cardinality")) {
            CardinalitySearch.search(db, screens, dir, sql, proposal.chosen_order, seed);
        } else if (options.contains("--search") || options.contains("--adaptive") || beam) {
            search(db, screens, dir, sql, aliases, proposal.chosen_order, proposal.preferred_order,
                    seed, options.contains("--adaptive") || beam, beam);
        } else if (!options.contains("--check")) {
            calibrate(db, dir, sql, hint, seed);
            Files.deleteIfExists(dir.resolve(seed + ".choice"));
        }
        var choice = CandidateOrders.resolve(dir, sql, graph, proposal.chosen_order, seed);
        var selected = choice.order();
        if (selected.isEmpty() && choice.feedbackSql() == null) {
            System.out.printf("%s unproven (no confirmed alternative)%n", seed);
            return;
        }
        String selectedHint = choice.feedbackSql() != null ? choice.feedbackSql()
                : JoinHintPolicy.measured(sql, aliases, selected);
        var props = new GuardProperties();
        props.setProfileDirectory(dir.toString());
        var scans = choice.feedbackSql() == null ? null : new LinkedHashMap<String, Double>();
        var decision = new PlanCostGuard(null, props).measured(sql, selectedHint,
                () -> inspect(db, sql, selectedHint, scans));
        if (scans != null && !decision.vetoed()) selected = CardinalitySearch.scanOrder(scans, proposal.chosen_order);
        System.out.printf("%s %s (%d pairs) order=%s%n", key(sql, selectedHint), decision.reason(),
                decision.measuredPairs(), selected);
    }

    private static void search(Probe db, IntFunction<Probe> screens, Path dir, String sql, List<String> aliases,
                               List<String> policy, List<String> preferred, String seed, boolean adaptive, boolean beam) throws Exception {
        // Revoke the previous selection before a new search. Interrupted searches
        // must not authorize an old order after a failed screen or confirmation.
        writeAtomically(dir, seed + ".choice", CandidateOrders.FALLBACK);
        var pool = CandidateOrders.rank(db, sql, policy, beam);
        var ranked = pool.ranked();
        System.out.printf("Search %s distinct plans=%d generated=%d legacy=%d%n",
                seed, ranked.size(), pool.generated(), pool.legacy().size());
        if (ranked.isEmpty()) return;
        List<String> queue;
        if (adaptive) {
            var shortlist = beam ? BeamSearch.shortlist(ranked, pool.legacy(), policy, preferred)
                                 : AdaptiveSearch.shortlist(ranked, policy, preferred);
            var picks = shortlist.stream().map(CandidateOrders.Ranked::order).toList();
            System.out.printf("Screening candidates=%d beam_only=%d%n", picks.size(),
                    picks.stream().filter(o -> !pool.legacy().contains(o)).count());
            long started = System.nanoTime();
            var orders = AdaptiveSearch.race(picks, policy, (order, cap) -> {
                String query = order.isEmpty() ? sql : JoinHintPolicy.measured(sql, aliases, order);
                Timing timing = measure(screens.apply(cap), query);
                System.out.printf("Adaptive %s %s%n", order.isEmpty() ? "PostgreSQL" : order, timing);
                return timing;
            });
            System.out.printf("Adaptive screening_ms=%d finalists=%s%n",
                    (System.nanoTime() - started) / 1_000_000L, orders);
            queue = orders.stream().map(o -> JoinHintPolicy.measured(sql, aliases, o)).toList();
        } else {
            queue = fixedScreen(screens.apply(SCREEN_MS), sql, aliases, policy, preferred, ranked);
        }
        // Screening times are never reused as confirmation evidence.
        for (String hint : queue) {
            String winner = key(sql, hint);
            calibrate(db, dir, sql, hint, winner);
            var profile = PlanProfile.read(dir, winner);
            if (profile != null && profile.qualifies() && profile.plans().equals(inspect(db, sql, hint))) {
                if (beam) {
                    var order = ranked.stream().map(CandidateOrders.Ranked::order)
                            .filter(o -> JoinHintPolicy.measured(sql, aliases, o).equals(hint))
                            .findFirst().orElseThrow();
                    if (!pool.legacy().contains(order)) BeamSearch.saveOrder(dir, winner, aliases, order);
                }
                writeAtomically(dir, seed + ".choice", winner);
                return;
            }
        }
    }

    private static List<String> fixedScreen(Probe screen, String sql, List<String> aliases,
                                            List<String> policy, List<String> preferred,
                                            List<CandidateOrders.Ranked> ranked) throws Exception {
        Timing baseline = measure(screen, sql);
        System.out.println("Screen PostgreSQL " + baseline);
        var finalists = new LinkedHashMap<String, Double>();
        for (var item : CandidateOrders.shortlist(ranked, policy, preferred)) {
            String hint = JoinHintPolicy.measured(sql, aliases, item.order());
            Timing timing = measure(screen, hint);
            System.out.printf("Screen %s %s%n", item.order(), timing);
            if (new Pair(false, baseline, timing).faster(SCREEN_MS)) {
                finalists.put(hint, timing.executionMs());
            }
        }
        var queue = new ArrayList<>(finalists.keySet());
        queue.sort(Comparator.comparingDouble(finalists::get));
        String policyHint = JoinHintPolicy.measured(sql, aliases, policy);
        if (queue.remove(policyHint)) {
            // PPO went first in the screen. Reverse the order and require a repeatable
            // margin before prioritizing a challenger over a viable policy.
            boolean preferAlternative = false;
            if (!queue.isEmpty() && new Pair(false, new Timing(finalists.get(policyHint), false),
                    new Timing(finalists.get(queue.getFirst()), false)).faster(SCREEN_MS)) {
                Timing alternative = measure(screen, queue.getFirst());
                Timing repeatPolicy = measure(screen, policyHint);
                preferAlternative = new Pair(true, repeatPolicy, alternative).faster(SCREEN_MS);
                System.out.printf("Reverse screen alternative=%s policy=%s%n", alternative, repeatPolicy);
            }
            queue.add(preferAlternative ? 1 : 0, policyHint);
        }
        return queue;
    }

    static void calibrate(Probe db, Path dir, String sql, String hint, String key) throws Exception {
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

    static boolean timeout(SQLException e) {
        return "57014".equals(e.getSQLState()) && e.getMessage() != null && e.getMessage().contains("statement timeout");
    }

    static Timing measure(Probe db, String sql) throws Exception {
        try {
            String result = db.query("EXPLAIN (ANALYZE, FORMAT JSON) " + sql);
            double ms = JSON.readTree(result).get(0).get("Execution Time").asDouble();
            if (!Double.isFinite(ms) || ms <= 0) throw new IllegalStateException("Invalid execution time");
            return new Timing(ms, false);
        } catch (SQLException e) {
            if (!timeout(e)) throw e;
            return new Timing(null, true);
        }
    }

    // For local experiments when the Docker database isn't the host's port 5432 instance.
    private static String docker(String sql, int timeout) throws Exception {
        var process = new ProcessBuilder("docker", "exec", "-e",
                "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=" + timeout,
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
