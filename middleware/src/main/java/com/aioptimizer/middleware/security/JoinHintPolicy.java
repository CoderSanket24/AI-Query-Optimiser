package com.aioptimizer.middleware.security;

import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

/** The optimizer can choose a permutation. Only Java constructs executable SQL. */
public final class JoinHintPolicy {
    private static final Pattern IDENTIFIER = Pattern.compile("[A-Za-z_][A-Za-z_0-9]*");

    public static boolean safeAlias(String alias) {
        return alias != null && IDENTIFIER.matcher(alias).matches();
    }

    public static String build(String approvedSql, List<String> aliases, List<?> order, boolean hint) {
        if (!hint) return approvedSql;
        Set<String> remaining = new HashSet<>(aliases);
        if (order == null || order.size() < 2 || order.size() != aliases.size()
                || remaining.size() != aliases.size()) throw invalidOrder();
        for (Object value : order) {
            if (!(value instanceof String alias) || !safeAlias(alias) || !remaining.remove(alias)) {
                throw invalidOrder();
            }
        }
        var tree = new StringBuilder("(".repeat(order.size() - 1)).append(order.getFirst());
        for (int i = 1; i < order.size(); i++) tree.append(' ').append(order.get(i)).append(')');
        return "/*+ Leading(" + tree + ") */ " + approvedSql;
    }

    private static SecurityException invalidOrder() {
        return new SecurityException("Optimizer returned an invalid join order.");
    }
}
