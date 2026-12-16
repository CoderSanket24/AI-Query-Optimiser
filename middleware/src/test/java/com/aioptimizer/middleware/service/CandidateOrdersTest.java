package com.aioptimizer.middleware.service;

import org.junit.jupiter.api.Test;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import static org.junit.jupiter.api.Assertions.*;

class CandidateOrdersTest {
    private static final String CHAIN = "SELECT a.id FROM movie a, studio b, role c, person d " +
            "WHERE a.id=b.id AND c.id=b.id AND d.id=c.id";
    private static final List<String> POLICY = List.of("a","b","c","d");

    @Test
    void exploresDifferentRootsAndKeepsEveryPrefixConnected() throws Exception {
        var graph = new QueryFeatureExtractor().extract(CHAIN);
        var orders = CandidateOrders.generate(graph, POLICY);
        assertEquals(POLICY, orders.getFirst());
        assertTrue(orders.contains(List.of("d","c","b","a")));
        assertTrue(orders.contains(List.of("b","a","c","d")));
        assertEquals(orders, CandidateOrders.generate(graph, POLICY));
        assertEquals(orders.size(), new HashSet<>(orders).size());
        for (var order : orders) {
            assertEquals(4, order.size());
            assertEquals(Set.of("a","b","c","d"), Set.copyOf(order));
            var seen = new HashSet<String>();
            for (var alias : order) {
                if (!seen.isEmpty()) assertTrue(seen.stream().anyMatch(other ->
                        Math.abs(alias.charAt(0) - other.charAt(0)) == 1));
                seen.add(alias);
            }
        }
    }

    @Test
    void refusesDisconnectedGraphsAndInvalidPolicyOrders() throws Exception {
        var extractor = new QueryFeatureExtractor();
        var disconnected = extractor.extract("SELECT a.id FROM movie a, studio b, role c, person d WHERE a.id=b.id AND c.id=d.id");
        assertTrue(CandidateOrders.generate(disconnected, POLICY).isEmpty());
        var graph = extractor.extract(CHAIN);
        assertTrue(CandidateOrders.generate(graph, List.of("a","c","b","d")).isEmpty());
        assertThrows(SecurityException.class, () -> CandidateOrders.generate(graph, List.of("a","b","c","c")));
    }

    @Test
    void rankingSkipsDuplicateAndUnchangedPlansAndNeverExecutesSql() throws Exception {
        var plans = CandidateOrders.rank(sql -> {
            assertTrue(sql.startsWith("EXPLAIN (FORMAT JSON, VERBOSE) "));
            int cost = !sql.contains("Leading(") || sql.contains("((a b)") ? 100 :
                    sql.contains("((d c)") ? 50 : 150;
            return "[{\"Plan\":{\"Total Cost\":" + cost + "}}]";
        }, CHAIN, POLICY);
        assertEquals(2, plans.size());
        assertEquals(List.of("d","c","b","a"), plans.getFirst().order());
        assertEquals(0.5, plans.getFirst().costRatio());
        assertEquals(1.5, plans.getLast().costRatio());
    }

    @Test
    void limitsLargeJoinSearchAndSupportsSelfJoins() throws Exception {
        var sql = new StringBuilder("SELECT a.id FROM movie a");
        var aliases = new java.util.ArrayList<>(List.of("a"));
        for(int i=1;i<=20;i++){
            aliases.add("b" + i);
            sql.append(" JOIN movie b").append(i).append(" ON a.id=b").append(i).append(".id");
        }
        var orders = CandidateOrders.generate(new QueryFeatureExtractor().extract(sql.toString()), aliases);
        assertTrue(orders.size() > 1 && orders.size() <= 32);
        assertEquals(aliases, orders.getFirst());
    }
}
