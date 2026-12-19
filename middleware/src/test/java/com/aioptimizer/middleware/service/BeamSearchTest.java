package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.security.JoinHintPolicy;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

import static org.junit.jupiter.api.Assertions.*;

class BeamSearchTest {
    private static final List<String> PPO = List.of("a","b","c","d","e","f","g","h");
    private static final String STAR = "SELECT min(a.id) FROM movie a, movie b, movie c, movie d, " +
            "movie e, movie f, movie g, movie h WHERE a.id=b.id AND a.id=c.id AND a.id=d.id " +
            "AND a.id=e.id AND a.id=f.id AND a.id=g.id AND a.id=h.id";
    @TempDir Path dir;

    @Test
    void preservesLegacyCandidatesAndExpandsBoundedConnectedPrefixes() throws Exception {
        var g = new QueryFeatureExtractor().extract(STAR);
        var original = CandidateOrders.generate(g, PPO);
        var rows = Map.of("h", 1.0, "a", 1e7);
        var orders = BeamSearch.expand(g, PPO, rows);
        assertEquals(64, orders.size());
        assertEquals(original, orders.subList(0, original.size()));
        assertEquals(64, new HashSet<>(orders).size());
        assertEquals(orders, BeamSearch.expand(g, PPO, rows));
        assertNotEquals(orders, BeamSearch.expand(g, PPO, Map.of("d", 1.0, "a", 1e7)));
        for (var order : orders) {
            assertEquals(PPO.size(), order.size());
            assertEquals(Set.copyOf(PPO), Set.copyOf(order));
            assertTrue(order.indexOf("a") <= 1);
        }
    }

    @Test
    void rejectsDisconnectedAndMalformedInputs() throws Exception {
        var g = new QueryFeatureExtractor().extract(STAR);
        var bad = new ArrayList<>(PPO);
        Collections.swap(bad, 0, 3);
        assertTrue(BeamSearch.expand(g, bad, Map.of()).isEmpty());
        bad.set(2,"d");
        assertThrows(SecurityException.class, () -> BeamSearch.expand(g, bad, Map.of()));
        var disconnected = new QueryFeatureExtractor().extract(STAR.replace(" AND a.id=h.id",""));
        assertTrue(BeamSearch.expand(disconnected, PPO, Map.of()).isEmpty());
    }

    @Test
    void allJobQueriesHaveDeterministicUniqueConnectedOrders() throws Exception {
        var path = Path.of("../ai_engine/eval/results/job_beam_113.json");
        if (!Files.exists(path)) path = Path.of("ai_engine/eval/results/job_beam_113.json");
        var jobs = PlanProfile.JSON.readTree(Files.readString(path));
        assertEquals(113, jobs.size());
        var ids = new HashSet<String>();
        int expanded = 0;
        for (var job : jobs) {
            var id = job.get("id").asString();
            assertTrue(ids.add(id));
            var policy = List.of(PlanProfile.JSON.treeToValue(job.get("chosen_order"), String[].class));
            var sql = Files.readString(path.getParent().resolve("../../benchmarks/job/queries/" + id + ".sql"));
            var g = new QueryFeatureExtractor().extract(sql);
            var existing = CandidateOrders.generate(g, policy);
            var orders = BeamSearch.expand(g, policy, Map.of());
            assertTrue(orders.size() <= 64 && !orders.isEmpty(), id);
            assertEquals(existing, orders.subList(0,existing.size()), id);
            assertEquals(orders.size(), new HashSet<>(orders).size(), id);
            if (orders.size() > existing.size()) expanded++;
            for (var order : orders) {
                assertEquals(policy.size(), order.size(), id);
                var seen = new HashSet<String>();
                for (String a : order) {
                    assertTrue(seen.isEmpty() || g.joinEdges.stream().anyMatch(e ->
                            (a.equals(e.leftAlias) && seen.contains(e.rightAlias)) ||
                            (a.equals(e.rightAlias) && seen.contains(e.leftAlias))), id);
                    assertTrue(seen.add(a), id);
                }
                assertEquals(Set.copyOf(policy), seen);
            }
        }
        assertTrue(expanded > 80);
    }

    @Test
    void usesOnlyBaseScanEstimatesAndIgnoresActuals() {
        var plan = PlanProfile.JSON.readTree("""
            {"Plan Rows":800000,"Plans":[
              {"Relation Name":"titles","Alias":"a","Plan Rows":320,"Actual Rows":3},
              {"Plans":[{"Relation Name":"titles","Alias":"b","Plan Rows":25}]},
              {"Alias":"sub","Plan Rows":42},{"Relation Name":"r","Alias":"c","Plan Rows":0}]}
            """);
        var rows = new HashMap<String,Double>();
        BeamSearch.scanRows(plan, rows);
        assertEquals(Map.of("a",320.0,"b",25.0),rows);
    }

    @Test
    void limitsTimingToEightAndPreservesPpoNominationAndThreeCheapest() {
        var ranked = new ArrayList<CandidateOrders.Ranked>();
        var legacy = new HashSet<List<String>>();
        for (int i=0;i<12;i++) {
            List<String> order = List.of("t"+i, "n");
            if (i>=3) legacy.add(order);
            ranked.add(new CandidateOrders.Ranked(order, i + 1));
        }
        var policy = ranked.getLast().order();
        var nomination = ranked.get(10).order();
        var picks = BeamSearch.shortlist(ranked, legacy, policy, nomination);
        assertEquals(8, picks.size());
        assertEquals(8, new HashSet<>(picks).size());
        assertTrue(picks.containsAll(ranked.subList(3,6)));
        assertTrue(picks.containsAll(ranked.subList(10,12)));
        assertEquals(ranked.subList(0,2),picks.subList(6,8));
        assertEquals(AdaptiveSearch.shortlist(ranked.subList(3,12),policy,nomination),
                BeamSearch.shortlist(ranked.subList(3,12),legacy,policy,nomination));
    }

    @Test
    void invalidOrUnmeasuredBeamChoiceDoesNotBypassTheLiveGuard() throws Exception {
        var g = new QueryFeatureExtractor().extract(STAR);
        var order = BeamSearch.expand(g,PPO,Map.of()).getLast();
        String seed = PlanProfile.key(STAR, JoinHintPolicy.measured(STAR,PPO,PPO));
        String key = PlanProfile.key(STAR, JoinHintPolicy.measured(STAR,PPO,order));
        BeamSearch.saveOrder(dir,key,PPO,order);
        Files.writeString(dir.resolve(seed+".choice"),key);
        var props = new com.aioptimizer.middleware.config.GuardProperties();
        props.setProfileDirectory(dir.toString());
        var guard = new PlanCostGuard(null,props);
        assertFalse(guard.select(STAR,g,PPO,true).applied());
        Files.writeString(dir.resolve(key+".beam"),"[999]");
        assertFalse(guard.select(STAR,g,PPO,true).applied());
        Files.writeString(dir.resolve(seed+".choice"),"../other");
        assertFalse(guard.select(STAR,g,PPO,true).applied());
    }

    @Test
    void onlyAConfirmedBeamWinnerCanBeRebuiltFromPositions() throws Exception {
        var g = new QueryFeatureExtractor().extract(STAR);
        var beamOnly = BeamSearch.expand(g, PPO, Map.of()).getLast();
        assertFalse(CandidateOrders.generate(g,PPO).contains(beamOnly));
        var hint = JoinHintPolicy.measured(STAR, PPO, beamOnly);
        var seed = PlanProfile.key(STAR, JoinHintPolicy.measured(STAR, PPO, PPO));
        var key = PlanProfile.key(STAR, hint);
        var calls = new ArrayList<String>();
        PlanProfile.Probe probe = sql -> {
            if (sql.startsWith("EXPLAIN (ANALYZE")) {
                calls.add(sql);
                return sql.endsWith(hint) ? "[{\"Execution Time\":20}]" : "[{\"Execution Time\":100}]";
            }
            if (sql.startsWith("EXPLAIN")) {
                int cost = sql.endsWith(hint) ? 10 : sql.contains("Leading(") ? 110 : 100;
                return "[{\"Plan\":{\"Total Cost\":"+cost+"}}]";
            }
            return "stats";
        };
        var proposal = new PlanProfiler.Proposal(STAR,PPO);
        PlanProfiler.run(probe, n -> probe, dir, proposal, List.of("--adaptive"));
        assertEquals("postgres", Files.readString(dir.resolve(seed+".choice")));
        PlanProfiler.run(probe, n -> probe, dir, proposal, List.of("--beam"));
        assertTrue(PlanProfile.read(dir,key).qualifies());
        assertEquals(beamOnly, CandidateOrders.resolve(dir,STAR,g,PPO,seed).order());
        int before = calls.size();
        PlanProfiler.run(probe, n -> probe, dir, proposal, List.of("--check"));
        assertEquals(before,calls.size());
        Path order = dir.resolve(key+".beam");
        assertTrue(Files.readString(order).matches("\\[[0-9, ]+\\]"));
        for (String invalid : List.of("[0,0,2,3,4,5,6,7]","[1,2,0,3,4,5,6,7]","[-1]","[99]","[0,1,2,3,4,5,6,7]")) {
            Files.writeString(order,invalid);
            assertThrows(Exception.class, () -> CandidateOrders.resolve(dir,STAR,g,PPO,seed));
        }
        Files.delete(order);
        assertThrows(IllegalArgumentException.class, () -> CandidateOrders.resolve(dir,STAR,g,PPO,seed));
    }
}
