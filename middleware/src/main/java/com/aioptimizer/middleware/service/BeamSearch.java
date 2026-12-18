package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.security.JoinHintPolicy;
import tools.jackson.databind.JsonNode;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

import static com.aioptimizer.middleware.service.CandidateOrders.Ranked;
import static com.aioptimizer.middleware.service.QueryFeatureExtractor.ExtractionResult;

/** Offline connected, left-deep beam. The server still has to confirm every winner. */
final class BeamSearch {
    private static final int LIMIT = 64;
    private static final int MAX_TABLES = 17;
    private record Prefix(List<String> order, Set<String> used, double score) {}

    static void scanRows(JsonNode plan, Map<String, Double> rows) {
        if (plan.has("Alias") && plan.has("Relation Name") && plan.has("Plan Rows")) {
            double n = plan.get("Plan Rows").asDouble();
            if (Double.isFinite(n) && n > 0) rows.put(plan.get("Alias").asString(), n);
        }
        if (plan.has("Plans")) for (var child : plan.get("Plans")) scanRows(child, rows);
    }

    static List<List<String>> expand(ExtractionResult graph, List<String> policy, Map<String,Double> rows) {
        var legacy = CandidateOrders.generate(graph, policy);
        if (legacy.isEmpty() || policy.size() > MAX_TABLES) return legacy;
        var edges = CandidateOrders.neighbors(graph);
        var weights = new LinkedHashMap<String, Double>();
        double max = rows.values().stream().mapToDouble(Math::log1p).max().orElse(0);
        for (int i = 0; i < policy.size(); i++) {
            String alias = policy.get(i);
            Double count = rows.get(alias.toLowerCase(Locale.ROOT));
            double size = count == null || max == 0 ? 0.5 : Math.log1p(count) / max;
            weights.put(alias, size + (double) i / policy.size());
        }
        List<Prefix> beam = List.of(new Prefix(List.of(), Set.of(), 0));
        for (int depth = 0; depth < policy.size(); depth++) {
            var next = new ArrayList<Prefix>();
            for (var prefix : beam) {
                for (var alias : policy) {
                    if (prefix.used.contains(alias)) continue;
                    int links = 0;
                    for (var other : edges.get(alias)) if (prefix.used.contains(other)) links++;
                    if (depth > 0 && links == 0) continue;
                    // Earlier prefixes influence more intermediate joins. More
                    // equality edges to the prefix discount the expansion cost.
                    double penalty = weights.get(alias) * (policy.size() - depth) / Math.max(1, links);
                    var order = new ArrayList<>(prefix.order);
                    order.add(alias);
                    next.add(new Prefix(List.copyOf(order), Set.copyOf(order), prefix.score + penalty));
                }
            }
            next.sort(Comparator.comparingDouble(Prefix::score));
            // Retain a route from each surviving start before filling by score.
            // Stable sort and policy-ordered expansion resolve ties deterministically.
            var starts = new HashSet<String>();
            var keep = new LinkedHashSet<Prefix>();
            for (var p : next) if (starts.add(p.order.getFirst())) keep.add(p);
            for (var p : next) {
                if (keep.size() == LIMIT) break;
                keep.add(p);
            }
            beam = List.copyOf(keep);
        }
        var orders = new LinkedHashSet<>(legacy);
        for (var prefix : beam) {
            if (orders.size() == LIMIT) break;
            orders.add(prefix.order);
        }
        return List.copyOf(orders);
    }

    // Preserve the first six Phase 4 choices, including PPO, an eligible
    // nomination and the three cheapest changed legacy plans.
    static List<Ranked> shortlist(List<Ranked> ranked, Set<List<String>> legacy,
                                  List<String> policy, List<String> preferred) {
        var prior = AdaptiveSearch.shortlist(ranked.stream().filter(p -> legacy.contains(p.order())).toList(),
                policy, preferred);
        var extra = ranked.stream().filter(p -> !legacy.contains(p.order())).toList();
        int count = Math.min(extra.size(), Math.max(2, AdaptiveSearch.WIDTH - prior.size()));
        var picks = new ArrayList<>(prior.subList(0, Math.min(prior.size(), AdaptiveSearch.WIDTH - count)));
        picks.addAll(extra.subList(0, count));
        return List.copyOf(picks);
    }

    // Persist positions into the parsed SQL only. Serving never re-runs a beam
    // or reads SQL text from a calibration file.
    static void saveOrder(Path dir, String winner, List<String> aliases, List<String> order) throws Exception {
        var positions = order.stream().map(aliases::indexOf).toList();
        PlanProfile.writeAtomically(dir, winner + ".beam", PlanProfile.JSON.writeValueAsString(positions));
    }

    static List<String> restore(Path dir, String winner, String sql, ExtractionResult graph) throws Exception {
        if (!winner.matches("[0-9a-f]{64}") || graph.tableRefs.size() > MAX_TABLES)
            throw new IllegalArgumentException("Invalid beam choice");
        Path path = dir.resolve(winner + ".beam");
        if (!Files.isRegularFile(path) || Files.size(path) > 256)
            throw new IllegalArgumentException("Missing or oversized beam order");
        var positions = PlanProfile.JSON.readTree(Files.readString(path));
        var aliases = graph.tableRefs.stream().map(t -> t.alias).toList();
        if (!positions.isArray() || positions.size() != aliases.size())
            throw new IllegalArgumentException("Invalid beam order length");
        var edges = CandidateOrders.neighbors(graph);
        var order = new ArrayList<String>();
        for (var index : positions) {
            if (!index.isInt() || index.asInt() < 0 || index.asInt() >= aliases.size())
                throw new IllegalArgumentException("Invalid alias index");
            var alias = aliases.get(index.asInt());
            if (order.contains(alias) || (!order.isEmpty() && Collections.disjoint(order, edges.get(alias))))
                throw new IllegalArgumentException("Invalid join prefix");
            order.add(alias);
        }
        String hint = JoinHintPolicy.measured(sql, aliases, order);
        if (!PlanProfile.key(sql, hint).equals(winner))
            throw new IllegalArgumentException("Order does not match the measured plan");
        return List.copyOf(order);
    }
}
