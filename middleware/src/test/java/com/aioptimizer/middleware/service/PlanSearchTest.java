package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.config.GuardProperties;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class PlanSearchTest {
    @TempDir Path dir;
    static final String SQL = "SELECT a.id FROM movie a, studio b, role c " +
            "WHERE a.id=b.id AND c.id=b.id AND a.id>10";
    static final List<String> PPO = List.of("a","b","c");
    static final List<String> BEST = List.of("c","b","a");
    static final PlanProfiler.Proposal proposal = new PlanProfiler.Proposal(SQL, PPO);

    // The estimated cheapest hint loses. A higher-cost, differently rooted order wins.
    static class Database implements PlanProfile.Probe {
        String stats = "initial";
        int bestRuns;
        boolean regress;
        public String query(String sql) {
            boolean best = sql.contains("Leading(((c b) a))");
            boolean hinted = sql.contains("Leading(");
            if (sql.startsWith("EXPLAIN (ANALYZE")) {
                if (best) bestRuns++;
                int ms = best && !(regress && bestRuns >= 3) ? 40 : hinted ? 120 : 100;
                return "[{\"Execution Time\":" + ms + "}]";
            }
            if (sql.startsWith("EXPLAIN")) {
                int cost = best ? 200 : hinted ? 75 : 100;
                return "[{\"Plan\":{\"Total Cost\":" + cost + "}}]";
            }
            return stats;
        }
    }

    PlanCostGuard guard(Database db) {
        var props = new GuardProperties();
        props.setProfileDirectory(dir.toString());
        return new PlanCostGuard(null, props) {
            @Override public Decision evaluate(String sql, String hint) {
                try {
                    return measured(sql, hint, () -> PlanProfile.inspect(db, sql, hint));
                } catch(Exception e) {
                    throw new AssertionError(e);
                }
            }
        };
    }

    PlanCostGuard.Selection choose(Database db, String sql, List<String> policy, boolean enabled) throws Exception {
        return guard(db).select(sql, new QueryFeatureExtractor().extract(sql), policy, enabled);
    }

    @Test
    void confirmsAnAlternativeIndependentlyBeforeServingIt() throws Exception {
        var db = new Database();
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        assertEquals(5, db.bestRuns);
        var selected = choose(db, SQL, PPO, true);
        assertEquals(BEST, selected.order());
        assertEquals("/*+ Leading(((c b) a)) */ " + SQL, selected.sql());
        assertTrue(selected.alternate());
        assertTrue(selected.skipPolicyFeedback());
        assertEquals(4, selected.decision().measuredPairs());
        assertEquals(5, db.bestRuns);
        assertEquals(SQL, choose(db, SQL, PPO, false).sql());
        assertEquals(SQL, choose(db, SQL, List.of("b","a","c"), true).sql());
        var other = SQL.replace(">10", ">11");
        assertEquals(other, choose(db, other, PPO, true).sql());
        db.stats = "new statistics";
        assertEquals("profile_stale", choose(db, SQL, PPO, true).decision().reason());
        assertEquals(SQL, choose(db, SQL, PPO, true).sql());
        db.stats = "initial";
        assertTrue(guard(db).observe(selected.decision(), -1));
        assertEquals(SQL, choose(db, SQL, PPO, true).sql());
    }

    @Test
    void keepsPolicyIfTheApparentAdvantageDisappearsInReverseOrder() throws Exception {
        var db = new Database() {
            @Override public String query(String sql) {
                if (sql.startsWith("EXPLAIN (ANALYZE") && sql.contains("Leading(((a b) c))")) {
                    return "[{\"Execution Time\":50}]";
                }
                return super.query(sql);
            }
        };
        var attempts = new java.util.concurrent.atomic.AtomicInteger();
        PlanProfile.Probe noisyScreen = sql -> {
            if (sql.startsWith("EXPLAIN (ANALYZE") && sql.contains("Leading(((c b) a))")
                    && attempts.incrementAndGet() > 1) return "[{\"Execution Time\":51}]";
            return db.query(sql);
        };
        PlanProfiler.run(db, cap -> noisyScreen, dir, proposal, List.of("--search"));
        var selected = choose(db, SQL, PPO, true);
        assertEquals(PPO, selected.order());
        assertFalse(selected.skipPolicyFeedback());
        assertEquals(4, selected.decision().measuredPairs());
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        assertEquals(BEST, choose(db, SQL, PPO, true).order());
    }

    @Test
    void losingRescreenWithdrawsAnEarlierWinner() throws Exception {
        var db = new Database();
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        assertEquals(BEST, choose(db, SQL, PPO, true).order());
        db.regress = true;
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        assertEquals(SQL, choose(db, SQL, PPO, true).sql());
        assertEquals("unproven", choose(db, SQL, PPO, true).decision().reason());
    }

    @Test
    void neverAcceptsAnOrderFromAChoiceFileAlone() throws Exception {
        var db = new Database();
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        var seed = PlanProfile.key(SQL, "/*+ Leading(((a b) c)) */ " + SQL);
        java.nio.file.Files.writeString(dir.resolve(seed + ".choice"), "SELECT 1");
        var result = choose(db, SQL, PPO, true);
        assertEquals(SQL, result.sql());
        assertTrue(result.decision().vetoed());
    }

    @Test
    void failedConfirmationKeepsPostgres() throws Exception {
        var db = new Database();
        db.regress = true;
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        assertEquals(3, db.bestRuns);
        assertEquals(SQL, choose(db, SQL, PPO, true).sql());
    }

    @Test
    void checkAndRankDoNotRunTimingTrials() throws Exception {
        PlanProfile.Probe db = sql -> {
            assertFalse(sql.contains("ANALYZE,"));
            return "[{\"Plan\":{\"Total Cost\":100}}]";
        };
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--rank"));
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--check"));
        assertThrows(IllegalArgumentException.class, () -> PlanProfiler.run(db, cap -> db, dir,
                new PlanProfiler.Proposal(SQL + "; SELECT 1", PPO), List.of("--search")));
    }

    @Test
    void addsOneEligibleNominationWithoutReplacingTheExistingShortlist() {
        var first = new CandidateOrders.Ranked(BEST, 0.7);
        var second = new CandidateOrders.Ranked(List.of("b", "c", "a"), 0.8);
        var policy = new CandidateOrders.Ranked(PPO, 1.5);
        var extra = new CandidateOrders.Ranked(List.of("b", "a", "c"), 2);
        var ranked = List.of(first, second, policy, extra);
        var original = List.of(policy, first, second);
        assertEquals(original, CandidateOrders.shortlist(ranked, PPO, null));
        assertEquals(original, CandidateOrders.shortlist(ranked, PPO, first.order()));
        assertEquals(original, CandidateOrders.shortlist(ranked, PPO, List.of("c", "a", "b")));
        assertEquals(List.of(policy, first, second, extra),
                CandidateOrders.shortlist(ranked, PPO, extra.order()));
    }

    @Test
    void nominationIsAdvisoryAndDoesNotBypassFailedConfirmation() throws Exception {
        var db = new Database();
        db.regress = true;
        var nominated = new PlanProfiler.Proposal(SQL, PPO, BEST);
        PlanProfiler.run(db, cap -> db, dir, nominated, List.of("--search"));
        assertEquals(3, db.bestRuns);
        assertEquals(SQL, choose(db, SQL, PPO, true).sql());
    }

    @Test
    void acceptsExistingAndEnrichedProposalFiles() throws Exception {
        var old = PlanProfile.JSON.readValue("""
                {"query":"SELECT 1","chosen_order":["a","b"]}
                """, PlanProfiler.Proposal.class);
        assertNull(old.preferred_order());
        var enriched = PlanProfile.JSON.readValue("""
                {"query":"SELECT 1","chosen_order":["a","b"],"preferred_order":["b","a"]}
                """, PlanProfiler.Proposal.class);
        assertEquals(List.of("b", "a"), enriched.preferred_order());
    }

    @Test
    void onlyTheAdditionalOrderCanWinOnFreshEvidence() throws Exception {
        var extra = List.of("b", "a", "c");
        var db = new Database() {
            @Override public String query(String sql) {
                boolean nominated = sql.contains("Leading(((b a) c))");
                if (sql.startsWith("EXPLAIN (ANALYZE")) {
                    return nominated ? "[{\"Execution Time\":35}]" : "[{\"Execution Time\":100}]";
                }
                if (!sql.startsWith("EXPLAIN") || !sql.contains("Leading(")) return super.query(sql);
                int cost = nominated ? 180 : sql.contains("((b c) a)") ? 105 : sql.contains("((a b) c)") ? 90 : 80;
                return "[{\"Plan\":{\"Total Cost\":" + cost + "}}]";
            }
        };
        PlanProfiler.run(db, cap -> db, dir, proposal, List.of("--search"));
        assertFalse(choose(db, SQL, PPO, true).applied());
        PlanProfiler.run(db, cap -> db, dir, new PlanProfiler.Proposal(SQL, PPO, extra), List.of("--search"));
        var selected = choose(db, SQL, PPO, true);
        assertEquals(extra, selected.order());
        assertTrue(selected.skipPolicyFeedback());
        assertEquals(4, selected.decision().measuredPairs());
    }
}
