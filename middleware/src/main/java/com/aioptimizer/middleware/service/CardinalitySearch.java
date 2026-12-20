package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.security.JoinHintPolicy;
import tools.jackson.databind.JsonNode;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.SQLException;
import java.util.*;
import java.util.function.IntFunction;

import static com.aioptimizer.middleware.service.PlanProfile.*;

/** Offline second pass. The baseline supplies evidence for nominations only. */
final class CardinalitySearch {
    private static final int MAX_JOINS = 8;
    private static final int MAX_TABLES = 17;
    private static final int SCREEN_LIMIT = 15_000;
    private static final long MAX_ROWS = 1_000_000_000L;
    static final String PREFIX = "rows:";

    // A bit refers to a position in the validated PPO permutation for the exact seed.
    record Fix(int mask, long rows) {}
    record Spec(boolean avoidLoops, List<Fix> fixes) {
        String hint(String sql, List<String> policy) {
            int n = policy.size();
            if (n < 2 || n > MAX_TABLES || fixes == null || fixes.size() > MAX_JOINS
                    || (!avoidLoops && fixes.isEmpty())) throw new IllegalArgumentException("Invalid feedback");
            var aliases = new ArrayList<String>();
            for (String alias : policy) {
                if (!JoinHintPolicy.safeAlias(alias)) throw new IllegalArgumentException("Invalid alias");
                aliases.add(alias.toLowerCase(Locale.ROOT));
            }
            if (new HashSet<>(aliases).size() != n) throw new IllegalArgumentException("Ambiguous aliases");
            var parts = new ArrayList<String>();
            if (avoidLoops) parts.add("Set(enable_nestloop off)");
            var seen = new HashSet<Integer>();
            for (Fix fix : fixes) {
                if (fix == null || fix.mask <= 0 || fix.mask >= (1 << n) - 1 || Integer.bitCount(fix.mask) < 2
                        || fix.rows < 1 || fix.rows > MAX_ROWS || !seen.add(fix.mask))
                    throw new IllegalArgumentException("Invalid cardinality correction");
                var names = new ArrayList<String>();
                for (int i = 0; i < n; i++) if ((fix.mask & (1 << i)) != 0) names.add(aliases.get(i));
                parts.add("Rows(" + String.join(" ", names) + " #" + fix.rows + ")");
            }
            return "/*+ " + String.join(" ", parts) + " */ " + sql;
        }

        void save(Path dir, String key) throws Exception {
            writeAtomically(dir, key + ".rows", JSON.writeValueAsString(this));
        }
    }

    static String restore(Path dir, String key, String sql, List<String> policy) throws Exception {
        if (!key.matches("[0-9a-f]{64}")) throw new IllegalArgumentException("Invalid profile key");
        var file = dir.resolve(key + ".rows");
        if (!Files.isRegularFile(file) || Files.size(file) > 2048)
            throw new IllegalArgumentException("Missing or oversized feedback");
        var saved = JSON.readTree(Files.readString(file));
        // Imported evidence can predate the live model. Restore the exact alias
        // sequence used to measure the masks, using only validated positions.
        var basis = saved.get("basis");
        if (basis != null) {
            if (!basis.isArray() || basis.size() != policy.size())
                throw new IllegalArgumentException("Invalid mask basis");
            var original = new ArrayList<String>();
            for (var i : basis) {
                if (!i.isInt() || i.asInt() < 0 || i.asInt() >= policy.size())
                    throw new IllegalArgumentException("Invalid alias position");
                original.add(policy.get(i.asInt()));
            }
            policy = original; // Spec.hint checks uniqueness before applying masks.
        }
        String hint = JSON.treeToValue(saved, Spec.class).hint(sql, policy);
        if (!key(sql, hint).equals(key)) throw new IllegalArgumentException("Mismatched profile key");
        return hint;
    }

    static List<String> scanOrder(Map<String, Double> scans, List<String> policy) {
        var names = new HashMap<String, String>();
        for (var alias : policy) names.put(alias.toLowerCase(Locale.ROOT), alias);
        if (!names.keySet().equals(scans.keySet()) || names.size() != policy.size())
            throw new IllegalArgumentException("Unexpected aliases in feedback plan");
        return scans.keySet().stream().map(names::get).toList();
    }

    record Evidence(List<Fix> fixes, double maxError, long probes) {
        List<Spec> candidates() {
            var options = new ArrayList<Spec>();
            if (!fixes.isEmpty()) options.add(new Spec(false, fixes));
            if (fixes.size() > 1) options.add(new Spec(false, List.of(fixes.getFirst())));
            if (probes >= 50_000) {
                options.add(new Spec(true, List.of()));
                if (!fixes.isEmpty()) options.add(new Spec(true, fixes));
            }
            return options;
        }
    }

    private record Observation(Fix fix, double error) {}
    private final Map<String, Integer> bits = new HashMap<>();
    private final List<Observation> observations = new ArrayList<>();
    private long probes;

    static Evidence analyze(JsonNode root, List<String> policy) {
        var input = new CardinalitySearch();
        if (policy.size() > MAX_TABLES) return new Evidence(List.of(), 1, 0);
        for (int i = 0; i < policy.size(); i++)
            input.bits.put(policy.get(i).toLowerCase(Locale.ROOT), 1 << i);
        int all = input.visit(root, 1, false);
        if (all != (1 << policy.size()) - 1) return new Evidence(List.of(), 1, 0);
        var sorted = input.observations.stream().filter(o -> o.fix.mask != all)
                .sorted(Comparator.comparingDouble(Observation::error).reversed()).toList();
        var fixes = sorted.stream().filter(o -> o.error >= 4).limit(MAX_JOINS).map(Observation::fix).toList();
        return new Evidence(fixes, sorted.isEmpty() ? 1 : sorted.getFirst().error, input.probes);
    }

    private int visit(JsonNode node, int parallelism, boolean repeated) {
        if (node.has("Relation Name")) return bits.getOrDefault(node.path("Alias").asString(""), 0);
        var children = node.path("Plans");
        boolean nested = "Nested Loop".equals(node.path("Node Type").asString(""));
        if (node.has("Workers Launched")) parallelism = node.get("Workers Launched").asInt() + 1;
        int mask = 0;
        for (int i = 0; i < children.size(); i++) {
            var child = children.get(i);
            boolean inner = nested && i == 1;
            if (inner) probes = Math.max(probes, child.path("Actual Loops").asLong(0));
            int part = visit(child, parallelism, repeated || inner);
            if (part == 0 || (mask & part) != 0) return 0;
            mask |= part;
        }
        // EXPLAIN reports rows per loop. A parameterized inner subtree is
        // sampled repeatedly for outer keys, so it is not a standalone join size.
        long loops = node.path("Actual Loops").asLong(0);
        if (!repeated && loops > 0 && loops <= parallelism && "Inner".equals(node.path("Join Type").asString(""))) {
            double actual = node.path("Actual Rows").asDouble(-1);
            double estimate = node.path("Plan Rows").asDouble(0);
            if (actual >= 0 && estimate > 0 && actual * loops <= MAX_ROWS) {
                double ratio = Math.max(1, actual) / Math.max(1, estimate);
                observations.add(new Observation(new Fix(mask, Math.max(1, Math.round(actual * loops))),
                        Math.max(ratio, 1 / ratio)));
            }
        }
        return mask;
    }

    private record Trial(Spec spec, double ms) {}

    static void search(Probe db, IntFunction<Probe> screens, Path dir, String sql,
                       List<String> policy, String seed) throws Exception {
        Path choice = dir.resolve(seed + ".choice");
        if (Files.exists(choice)) {
            if (!CandidateOrders.FALLBACK.equals(Files.readString(choice).strip())) return;
        } else if (Files.exists(dir.resolve(seed + ".json"))) {
            return; // A directly calibrated PPO profile has no choice file.
        }
        writeAtomically(dir, seed + ".choice", CandidateOrders.FALLBACK);
        if (policy.size() > MAX_TABLES) return;
        JsonNode baseline;
        try {
            baseline = JSON.readTree(screens.apply(SCREEN_LIMIT).query(
                    "EXPLAIN (ANALYZE, FORMAT JSON) " + sql)).get(0);
        } catch (SQLException e) {
            if (!PlanProfiler.timeout(e)) throw e;
            System.out.println("Feedback baseline timeout");
            return;
        }
        double ms = baseline.get("Execution Time").asDouble();
        if (!Double.isFinite(ms) || ms <= 0) throw new IllegalArgumentException("Invalid baseline");
        var evidence = analyze(baseline.get("Plan"), policy);
        int cap = Math.clamp((long) Math.ceil(ms + 250), 500, SCREEN_LIMIT);
        System.out.printf(Locale.ROOT, "Feedback baseline_ms=%.3f qerror=%.2f fixes=%d probes=%d cap_ms=%d%n",
                ms, evidence.maxError, evidence.fixes.size(), evidence.probes, cap);
        var viable = new ArrayList<Trial>();
        for (var spec : evidence.candidates()) {
            var timing = PlanProfiler.measure(screens.apply(cap), spec.hint(sql, policy));
            System.out.printf("Feedback trial fixes=%d avoidLoops=%s %s%n", spec.fixes.size(), spec.avoidLoops, timing);
            if (new Pair(false, new Timing(ms, false), timing).faster(cap))
                viable.add(new Trial(spec, timing.executionMs()));
        }
        viable.sort(Comparator.comparingDouble(Trial::ms));
        for (var trial : viable.stream().limit(2).toList()) {
            String hint = trial.spec.hint(sql, policy);
            String winner = key(sql, hint);
            PlanProfiler.calibrate(db, dir, sql, hint, winner);
            var profile = read(dir, winner);
            if (profile != null && profile.qualifies() && profile.plans().equals(inspect(db, sql, hint))) {
                trial.spec.save(dir, winner);
                writeAtomically(dir, seed + ".choice", PREFIX + winner);
                return;
            }
        }
    }
}
