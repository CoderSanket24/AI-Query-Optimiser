package com.aioptimizer.middleware.service;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;

import static com.aioptimizer.middleware.service.PlanProfile.*;

/** Offline trials only. Screening observations never become profile evidence. */
final class AdaptiveSearch {
    private static final int WIDTH = 8;
    private static final List<Integer> DEADLINES = List.of(
            3_000, 10_000, 30_000, QueryTelemetryService.STATEMENT_TIMEOUT_MS);
    private static final List<String> DEFAULT = List.of();

    @FunctionalInterface
    interface Trial {
        // An empty order denotes unhinted PostgreSQL.
        Timing measure(List<String> order, int timeoutMs) throws Exception;
    }

    private record Result(List<String> order, Timing time) {}

    static List<CandidateOrders.Ranked> shortlist(List<CandidateOrders.Ranked> ranked,
                                                   List<String> policy, List<String> preferred) {
        var picks = new LinkedHashSet<>(CandidateOrders.shortlist(ranked, policy, preferred));
        // Near the top of the cost ranking, two orders can share a first
        // table but build very different intermediate joins.
        picks.addAll(ranked.subList(0, Math.min(3, ranked.size())));
        var starts = new HashSet<String>();
        for (var pick : picks) starts.add(pick.order().getFirst());
        for (var item : ranked) {
            if (picks.size() == WIDTH) break;
            if (starts.add(item.order().getFirst())) picks.add(item);
        }
        for (var item : ranked) {
            if (picks.size() == WIDTH) break;
            picks.add(item);
        }
        return List.copyOf(picks);
    }

    static List<List<String>> race(List<List<String>> orders, List<String> policy, Trial trial)
            throws Exception {
        var active = orders;
        int stage = 0;
        int round = 0;
        while (!active.isEmpty()) {
            int cap = DEADLINES.get(stage);
            boolean reverse = round++ % 2 == 1;
            System.out.printf("Adaptive round=%d candidates=%d deadline_ms=%d reverse=%s%n",
                    round, active.size(), cap, reverse);
            var times = new ArrayList<Result>();
            Timing baseline = reverse ? null : trial.measure(DEFAULT, cap);
            for (var order : reverse ? active.reversed() : active) {
                Timing timing = trial.measure(order, cap);
                if (timing.completed()) times.add(new Result(order, timing));
            }
            if (reverse) baseline = trial.measure(DEFAULT, cap);
            if (reverse) java.util.Collections.reverse(times); // stable ties across both run orders
            times.sort(Comparator.comparingDouble(r -> r.time.executionMs()));

            var viable = new ArrayList<List<String>>();
            for (var result : times) {
                if (new Pair(reverse, baseline, result.time).faster(cap)) viable.add(result.order);
            }
            if (viable.isEmpty()) {
                // If PostgreSQL completed, no cancelled competitor proved a gain.
                // Otherwise retry unresolved comparisons, including near-deadline
                // completions without the 20% margin. Never impute a timeout.
                if (!baseline.timedOut() || ++stage >= DEADLINES.size()) return List.of();
                if (!times.isEmpty()) active = times.stream().map(Result::order).toList();
                continue;
            }

            // Give an already competitive policy priority over a marginal win.
            if (viable.contains(policy) && !viable.getFirst().equals(policy)) {
                Timing policyTime = times.stream().filter(r -> r.order.equals(policy))
                        .findFirst().orElseThrow().time;
                boolean beaten = new Pair(false, policyTime, times.getFirst().time).faster(cap);
                if (beaten && viable.size() <= 2) {
                    // Recheck the challenger and policy in reverse relative order.
                    var challenger = viable.getFirst();
                    boolean policyFirst = (active.indexOf(policy) < active.indexOf(challenger)) != reverse;
                    Timing first = trial.measure(policyFirst ? challenger : policy, cap);
                    Timing second = trial.measure(policyFirst ? policy : challenger, cap);
                    beaten = (policyFirst ? new Pair(true, second, first)
                                          : new Pair(false, first, second)).faster(cap);
                }
                if (!beaten) {
                    viable.remove(policy);
                    viable.addFirst(policy);
                }
            }
            if (viable.size() <= 2) return List.copyOf(viable);
            int keep = Math.min(viable.size(), (active.size() + 1) / 2);
            active = List.copyOf(viable.subList(0, keep));
        }
        return List.of();
    }
}
