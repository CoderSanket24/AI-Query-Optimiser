package com.aioptimizer.middleware.service;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.IntStream;

import static com.aioptimizer.middleware.service.PlanProfile.Timing;
import static com.aioptimizer.middleware.service.PlanSearchTest.*;
import static org.junit.jupiter.api.Assertions.*;

class AdaptiveSearchTest {
    @TempDir Path dir;
    static final Timing TIMEOUT = new Timing(null, true);
    static Timing time(double ms) { return new Timing(ms, false); }

    @Test
    void widensTheShortlistWithDiverseRootsAndKeepsOnlyGeneratedOrders() {
        var ranked = IntStream.range(0, 14)
                .mapToObj(i -> new CandidateOrders.Ranked(List.of("t" + (i % 8), "x" + i), i + 1))
                .toList();
        var policy = ranked.get(12).order();
        var nomination = ranked.get(13).order();
        var picks = AdaptiveSearch.shortlist(ranked, policy, nomination);
        assertEquals(8, picks.size());
        assertTrue(picks.containsAll(CandidateOrders.shortlist(ranked, policy, nomination)));
        assertEquals(8, picks.stream().map(p -> p.order().getFirst()).distinct().count());
        assertEquals(AdaptiveSearch.shortlist(ranked, policy, null),
                AdaptiveSearch.shortlist(ranked, policy, List.of("unknown")));
    }

    @Test
    void considersCloseAlternativesSharingAStartingTableWithoutALearnedNomination() {
        var ranked = IntStream.range(0, 12)
                .mapToObj(i -> new CandidateOrders.Ranked(
                        List.of(i < 3 ? "same" : "t" + i, "next" + i), 1 + i * 0.01))
                .toList();
        var policy = ranked.getLast().order();
        var picks = AdaptiveSearch.shortlist(ranked, policy, null);
        assertEquals(8, picks.size());
        assertTrue(picks.containsAll(ranked.subList(0, 3)));
        assertTrue(picks.containsAll(CandidateOrders.shortlist(ranked, policy, null)));
        assertTrue(picks.stream().map(p -> p.order().getFirst()).distinct().count() >= 6);
    }

    @Test
    void allTimeoutsCarryEveryOrderForwardAndTheLastOneCanWin() throws Exception {
        var proposals = List.of(PPO, BEST);
        var calls = new ArrayList<Integer>();
        var winners = AdaptiveSearch.race(proposals, PPO, (order, cap) -> {
            calls.add(cap);
            if (cap == 3000) return TIMEOUT;
            return order.equals(BEST) ? time(5100) : TIMEOUT;
        });
        assertEquals(List.of(BEST), winners);
        assertEquals(List.of(3000, 3000, 3000, 10000, 10000, 10000), calls);
    }

    @Test
    void ambiguousNearDeadlineResultGetsAnotherChance() throws Exception {
        var winners = AdaptiveSearch.race(List.of(PPO), PPO, (order, cap) ->
                order.isEmpty() ? (cap == 3000 ? TIMEOUT : time(5000)) : time(2750));
        assertEquals(List.of(PPO), winners);
    }

    @Test
    void neverUsesTheCapAsACompletionTimeAndStopsAtTheLiveLimit() throws Exception {
        var caps = new ArrayList<Integer>();
        var winners = AdaptiveSearch.race(List.of(PPO), PPO, (order, cap) -> {
            if (order.isEmpty()) caps.add(cap);
            return TIMEOUT;
        });
        assertTrue(winners.isEmpty());
        assertEquals(List.of(3000, 10000, 30000, 50000), caps);
    }

    @Test
    void halvesCompletedContendersAndAlternatesTheBaseline() throws Exception {
        var orders = IntStream.range(0, 8).mapToObj(i -> List.of(String.valueOf(i))).toList();
        var visits = new ArrayList<String>();
        var winners = AdaptiveSearch.race(orders, PPO, (order, cap) -> {
            assertEquals(3000, cap);
            visits.add(order.isEmpty() ? "pg" : order.getFirst());
            return time(order.isEmpty() ? 1000 : 100 + Integer.parseInt(order.getFirst()) * 50);
        });
        assertEquals(List.of("pg","0","1","2","3","4","5","6","7",
                "3","2","1","0","pg","pg","0","1"), visits);
        assertEquals(orders.subList(0, 2), winners);
    }

    @Test
    void aFastDefaultEndsTheSearchWithoutRetryingFailedCandidates() throws Exception {
        var winners = AdaptiveSearch.race(List.of(PPO, BEST), PPO, (order, cap) -> {
            assertEquals(3000, cap);
            return order.isEmpty() ? time(100) : order.equals(PPO) ? time(91) : TIMEOUT;
        });
        assertTrue(winners.isEmpty());
    }

    @Test
    void aSmallAdvantageDoesNotDisplaceThePolicy() throws Exception {
        var winners = AdaptiveSearch.race(List.of(PPO, BEST), PPO, (order, cap) ->
                time(order.isEmpty() ? 100 : order.equals(PPO) ? 50 : 46));
        assertEquals(PPO, winners.getFirst());
    }

    @Test
    void admissionUsesFreshPairsOnlyAndAFailedRetryWithdrawsTheChoice() throws Exception {
        var db = new Database();
        PlanProfiler.run(db, cap -> sql -> {
            if (cap == 3000) throw new SQLException("statement timeout", "57014");
            return db.query(sql);
        }, dir, proposal, List.of("--adaptive"));
        var seed = PlanProfile.key(SQL, "/*+ Leading(((a b) c)) */ " + SQL);
        var choice = dir.resolve(seed + ".choice");
        var profile = PlanProfile.read(dir, Files.readString(choice).strip());
        assertTrue(profile.qualifies());
        assertEquals(4, profile.pairs().size());
        assertEquals(5, db.bestRuns);
        assertEquals(BEST, CandidateOrders.resolve(dir, SQL, new QueryFeatureExtractor().extract(SQL), PPO, seed).order());
        assertThrows(SQLException.class, () -> PlanProfiler.run(db, cap -> sql -> {
            throw new SQLException("cancelled by user", "57014");
        }, dir, proposal, List.of("--adaptive")));
        assertEquals("postgres", Files.readString(choice).strip());
    }

    @Test
    void regressionDuringConfirmationRetainsPostgres() throws Exception {
        var db = new Database();
        db.regress = true;
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--adaptive"));
        var seed = PlanProfile.key(SQL, "/*+ Leading(((a b) c)) */ " + SQL);
        assertTrue(CandidateOrders.resolve(dir, SQL, new QueryFeatureExtractor().extract(SQL), PPO, seed).order().isEmpty());
    }

    @Test
    void reversesTheChallengerComparisonAndKeepsPolicyIfItsLeadDisappears() throws Exception {
        var visits = new ArrayList<List<String>>();
        var result = AdaptiveSearch.race(List.of(PPO, BEST), PPO, (order, cap) -> {
            visits.add(order);
            if (order.isEmpty()) return time(200);
            if (order.equals(PPO)) return time(100);
            return time(visits.size() == 3 ? 70 : 98);
        });
        assertEquals(List.of(List.of(), PPO, BEST, BEST, PPO), visits);
        assertEquals(List.of(PPO, BEST), result);
    }

    @Test
    void invalidPlansNeverReachTheTimingScreen() throws Exception {
        PlanProfile.Probe same = sql -> {
            assertTrue(sql.startsWith("EXPLAIN (FORMAT JSON"));
            return "[{\"Plan\":{\"Total Cost\":100}}]";
        };
        PlanProfiler.run(same, cap -> sql -> fail("No changed plan should execute"),
                dir, proposal, List.of("--adaptive"));
        var seed = PlanProfile.key(SQL, "/*+ Leading(((a b) c)) */ " + SQL);
        assertEquals("postgres", Files.readString(dir.resolve(seed + ".choice")));
    }

    @Test
    void timeoutRecoveryStillNeedsFourFreshPairsAtTheOriginalLimit() throws Exception {
        var selected = new Database() {
            @Override public String query(String sql) {
                if (sql.startsWith("EXPLAIN (ANALYZE") && sql.contains("Leading(((c b) a))")) {
                    return "[{\"Execution Time\":5100}]";
                }
                return super.query(sql);
            }
        };
        PlanProfile.Probe db = sql -> {
            if (sql.startsWith("EXPLAIN (ANALYZE") && !sql.contains("Leading(")) {
                throw new SQLException("statement timeout", "57014");
            }
            return selected.query(sql);
        };
        PlanProfiler.run(db, cap -> sql -> {
            if (cap < 5100 || !sql.contains("Leading(((c b) a))")) {
                throw new SQLException("statement timeout", "57014");
            }
            return selected.query(sql);
        }, dir, proposal, List.of("--adaptive"));
        String winner = PlanProfile.key(SQL, "/*+ Leading(((c b) a)) */ " + SQL);
        var profile = PlanProfile.read(dir, winner);
        assertTrue(profile.qualifies());
        assertEquals(50_000, profile.timeoutMs());
        for (var pair : profile.pairs()) {
            assertNull(pair.postgres().executionMs());
            assertTrue(pair.postgres().timedOut());
            assertEquals(5100.0, pair.candidate().executionMs());
        }
    }

    @Test
    void conflictingModesAreRejected() {
        assertThrows(IllegalArgumentException.class, () ->
                PlanProfiler.main(new String[]{"unread.json", "unused", "--search", "--adaptive"}));
    }
}
