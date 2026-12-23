package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.config.GuardProperties;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static com.aioptimizer.middleware.service.PlanProfile.*;
import static org.junit.jupiter.api.Assertions.*;

class MeasuredPlanGuardTest {
    private static final String SQL = "SELECT min(t.title) FROM title t, movie_link m " +
            "WHERE t.id=m.movie_id AND t.production_year=1998";
    private static final String HINT = "/*+ Leading((m t)) */ " + SQL;
    private static final Plans PLANS = new Plans("db", "default", "candidate", 3.16);
    private static final int CAP = QueryTelemetryService.STATEMENT_TIMEOUT_MS;
    private static final Timing BASE = new Timing(100.0, false);
    private static final Timing FAST = new Timing(90.0, false);
    private static final Timing TIMEOUT = new Timing(null, true);
    private static final Pair A = new Pair(false, BASE, FAST);
    private static final Pair B = new Pair(true, BASE, FAST);
    @TempDir Path dir;

    private PlanCostGuard guard() {
        var config = new GuardProperties();
        config.setProfileDirectory(dir.toString());
        return new PlanCostGuard(null, config);
    }

    private PlanProfile profile(Pair... pairs) {
        return new PlanProfile(key(SQL, HINT), "timestamp", PLANS, CAP, List.of(pairs), null);
    }

    @Test
    void requiresAlternationAndAWinningConfirmation() {
        assertTrue(profile(A, B, A, B).qualifies());
        assertFalse(profile(A, B, A).qualifies());
        assertFalse(profile(A, A, A, A).qualifies());
        assertFalse(profile(A, B, A, new Pair(true, BASE, new Timing(90.1, false))).qualifies());
        assertFalse(profile(A, B, A, new Pair(true, BASE, TIMEOUT)).qualifies());
        assertFalse(new Plans("db", "same", "same", 1.0).changed());
    }

    @Test
    void onlyWideMeasuredCandidateGetsMorePlanningTime() throws Exception {
        var aliases = java.util.stream.IntStream.range(0,17).mapToObj(i -> "t"+i).toList();
        var hint = com.aioptimizer.middleware.security.JoinHintPolicy.measured(SQL, aliases, aliases);
        String candidate = "EXPLAIN (FORMAT JSON, VERBOSE) " + hint;
        assertEquals(8, PlanCostGuard.inspectionSeconds(candidate, hint));
        assertEquals(2, PlanCostGuard.inspectionSeconds("EXPLAIN (FORMAT JSON, VERBOSE) " + SQL, hint));
        assertEquals(2, PlanCostGuard.inspectionSeconds("SELECT current_database()", hint));
        assertEquals(2, PlanCostGuard.inspectionSeconds("EXPLAIN (FORMAT JSON, VERBOSE) " + HINT, HINT));
        assertEquals(2, PlanCostGuard.inspectionSeconds("EXPLAIN ANALYZE " + hint, hint));
    }

    @Test
    void requiresHeadroomWhenPostgresTimesOut() {
        assertTrue(new Pair(false, TIMEOUT, new Timing(0.8 * CAP, false)).faster(CAP));
        assertFalse(new Pair(false, TIMEOUT, new Timing(0.8 * CAP + 1, false)).faster(CAP));
        assertFalse(new Pair(false, TIMEOUT, TIMEOUT).faster(CAP));
        assertFalse(new Pair(false, new Timing(null, false), FAST).faster(CAP));
    }

    @Test
    void coldAndUnprovenQueriesSkipDatabaseProbes() throws Exception {
        profile(A, B, A).save(dir);
        assertEquals("unproven", guard().evaluate(SQL, HINT).reason());
        assertEquals("unprofiled", guard().evaluate(SQL.replace("1998", "1999"),
                HINT.replace("1998", "1999")).reason());
        assertEquals("unprofiled", guard().evaluate(SQL, HINT.replace("(m t)", "(t m)")).reason());
    }

    @Test
    void everyHeldOutProposalKeepsPostgresWithoutAnExactProfile() throws Exception {
        var root = Path.of("../ai_engine");
        if (!Files.isDirectory(root)) root = Path.of("ai_engine");
        var plans = PlanProfile.JSON.readTree(Files.readString(root.resolve("eval/results/job_unseen.json")))
                .get("plans");
        assertEquals(113, plans.size());
        var extractor = new QueryFeatureExtractor();
        var guard = guard();
        try (var paths = Files.list(root.resolve("benchmarks/job/queries"))) {
            var files = paths.filter(p -> p.toString().endsWith(".sql")).toList();
            assertEquals(113, files.size());
            for (Path path : files) {
                String id = path.getFileName().toString().replace(".sql", "");
                String sql = Files.readString(path).strip();
                var order = List.of(PlanProfile.JSON.treeToValue(plans.get(id).get("order"), String[].class));
                var selection = guard.select(sql, extractor.extract(sql), order, true);
                assertEquals("unprofiled", selection.decision().reason(), id);
                assertFalse(selection.applied(), id);
                assertEquals(sql, selection.sql(), id);
            }
        }
    }

    @Test
    void acceptsHigherEstimatedCostOnlyWhileEvidenceMatches() throws Exception {
        profile(A, B, A, B).save(dir);
        var decision = guard().measured(SQL, HINT, () -> PLANS);
        assertFalse(decision.vetoed());
        assertEquals(4, decision.measuredPairs());
        assertEquals("measured_faster", decision.reason());
        var stale = guard().measured(SQL, HINT, () -> new Plans("changed", "default", "candidate", 3.16));
        assertTrue(stale.vetoed());
        assertEquals("profile_stale", stale.reason());
        assertTrue(guard().measured(SQL, HINT, () -> new Plans("db", "other", "candidate", 3.16)).vetoed());
    }

    @Test
    void persistsSuspensionAcrossRestartsUntilRecalibrated() throws Exception {
        var guard = guard();
        profile(A, B, A, B).save(dir);
        var decision = guard.measured(SQL, HINT, () -> PLANS);
        assertFalse(guard.observe(decision, 130));
        assertTrue(guard.observe(decision, 131));
        assertEquals("profile_suspended", guard().evaluate(SQL, HINT).reason());
        profile(A, B, A, B).save(dir);
        var recalibrated = guard.measured(SQL, HINT, () -> PLANS);
        assertFalse(recalibrated.vetoed());
        assertTrue(guard.observe(recalibrated, QueryTelemetryService.EXEC_TIME_MISSING));
        assertEquals("profile_suspended", guard().evaluate(SQL, HINT).reason());
    }

    @Test
    void extractsJobCommaJoinWithoutTreatingFiltersAsEdges() throws Exception {
        var result = new QueryFeatureExtractor().extract(SQL);
        assertEquals(2, result.tableRefs.size());
        assertEquals(1, result.joinEdges.size());
        assertEquals("t", result.joinEdges.getFirst().leftAlias);
        assertEquals("m", result.joinEdges.getFirst().rightAlias);
    }
}
