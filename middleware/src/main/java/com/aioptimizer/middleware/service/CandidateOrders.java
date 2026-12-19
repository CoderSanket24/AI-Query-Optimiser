package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.security.JoinHintPolicy;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

/** Bounded search. Only edges extracted from the admitted SQL can extend a prefix. */
final class CandidateOrders {
    private static final int LIMIT = 32;
    record Ranked(List<String> order, double costRatio) {}

    static final String FALLBACK = "postgres";

    // A choice holds a digest or a fallback marker. Rebuild hints from the parsed query,
    // never from text on disk. The caller must still validate the exact timing profile.
    record Choice(List<String> order, String feedbackSql) {
        Choice(List<String> order) { this(order, null); }
    }

    static Choice resolve(Path dir, String sql, QueryFeatureExtractor.ExtractionResult graph,
                          List<String> policy, String seedKey) throws Exception {
        Path choice = dir.resolve(seedKey + ".choice");
        if (!Files.exists(choice)) return new Choice(policy);
        String selected = Files.readString(choice).strip();
        if (FALLBACK.equals(selected)) return new Choice(List.of());
        if (selected.equals(seedKey)) return new Choice(policy);
        if (selected.startsWith(CardinalitySearch.PREFIX)) {
            String digest = selected.substring(CardinalitySearch.PREFIX.length());
            return new Choice(List.of(), CardinalitySearch.restore(dir, digest, sql, policy));
        }
        var aliases = graph.tableRefs.stream().map(t -> t.alias).toList();
        for (var order : generate(graph, policy)) {
            if (PlanProfile.key(sql, JoinHintPolicy.measured(sql, aliases, order)).equals(selected)) {
                return new Choice(order);
            }
        }
        return new Choice(BeamSearch.restore(dir, selected, sql, graph));
    }

    // Keep the policy and add low-cost alternatives with distinct starting tables.
    static List<Ranked> shortlist(List<Ranked> ranked, List<String> policy, List<String> preferred) {
        var result = new LinkedHashSet<Ranked>();
        ranked.stream().filter(p -> p.order.equals(policy)).findFirst().ifPresent(result::add);
        var starts = new HashSet<String>();
        for (var item : ranked) {
            if (starts.add(item.order.getFirst())) result.add(item);
            if (result.size() == 3) break;
        }
        for (var item : ranked) {
            if (result.size() == 3) break;
            result.add(item);
        }
        // Preserve all three original opportunities. A prediction may add one
        // plan already generated and deduplicated for this exact statement.
        if (preferred != null) {
            ranked.stream().filter(p -> p.order.equals(preferred)).findFirst().ifPresent(result::add);
        }
        return List.copyOf(result);
    }

    static List<Ranked> rank(PlanProfile.Probe db, String sql, List<String> policy) throws Exception {
        return rank(db, sql, policy, false).ranked();
    }

    record Pool(List<Ranked> ranked, Set<List<String>> legacy, int generated) {}

    static Pool rank(PlanProfile.Probe db, String sql, List<String> policy, boolean beam) throws Exception {
        var query = new QueryFeatureExtractor().extract(sql);
        var aliases = query.tableRefs.stream().map(t -> t.alias).toList();
        var legacy = generate(query, policy);
        if (legacy.isEmpty()) return new Pool(List.of(), Set.of(), 0);
        var rows = new HashMap<String, Double>();
        var original = PlanProfile.estimate(db, sql, beam ? rows : null);
        var orders = beam ? BeamSearch.expand(query, policy, rows) : legacy;
        var seen = new HashSet<String>();
        seen.add(original.hash());
        var ranked = new ArrayList<Ranked>();
        for (var order : orders) {
            String hint = JoinHintPolicy.measured(sql, aliases, order);
            var plan = PlanProfile.estimate(db, hint);
            if (seen.add(plan.hash())) ranked.add(new Ranked(order, plan.cost() / original.cost()));
        }
        ranked.sort(Comparator.comparingDouble(Ranked::costRatio));
        return new Pool(List.copyOf(ranked), Set.copyOf(legacy), orders.size());
    }

    static Map<String, Set<String>> neighbors(QueryFeatureExtractor.ExtractionResult query) {
        var aliases = query.tableRefs.stream().map(t -> t.alias).toList();
        Map<String, Set<String>> graph = new HashMap<>();

        for (var alias : aliases) graph.put(alias, new HashSet<>());
        for (var edge : query.joinEdges) {
            if (!graph.containsKey(edge.leftAlias) || !graph.containsKey(edge.rightAlias)) return Map.of();
            graph.get(edge.leftAlias).add(edge.rightAlias);
            graph.get(edge.rightAlias).add(edge.leftAlias);
        }
        return graph;
    }

    static List<List<String>> generate(QueryFeatureExtractor.ExtractionResult query, List<String> policy) {
        var aliases = query.tableRefs.stream().map(t -> t.alias).toList();
        JoinHintPolicy.build("", aliases, policy, true);
        var graph = neighbors(query);
        if (graph.isEmpty()) return List.of();
        var prefix = new HashSet<String>();
        for (String alias : policy) {
            if (!prefix.isEmpty() && Collections.disjoint(graph.get(alias), prefix)) return List.of();
            prefix.add(alias);
        }
        // Explore different starting relations. Grow a connected tree by preferring
        // PPO's earlier choices, then its later choices, then low-degree relations.
        var leavesFirst = policy.stream().sorted(Comparator.comparingInt(a -> graph.get(a).size())).toList();
        var orders = new LinkedHashSet<List<String>>();
        for (var priority : List.of(policy, policy.reversed(), leavesFirst, aliases)) {
            for (var start : policy) {
                var order = new LinkedHashSet<String>();
                order.add(start);
                while (order.size() < aliases.size()) {
                    String next = priority.stream().filter(a -> !order.contains(a))
                            .filter(a -> !Collections.disjoint(graph.get(a), order)).findFirst().orElseThrow();
                    order.add(next);
                }
                orders.add(List.copyOf(order));
                if (orders.size() == LIMIT) return List.copyOf(orders);
            }
        }
        return List.copyOf(orders);
    }
}
