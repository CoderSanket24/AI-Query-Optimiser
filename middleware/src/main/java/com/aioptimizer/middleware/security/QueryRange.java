package com.aioptimizer.middleware.security;

import java.util.regex.Pattern;

/** Numeric predicates supported by the reviewed IMDb workload. Bounds are inclusive. */
record QueryRange(String family, long low, long high) {
    private static final Pattern YEAR = Pattern.compile(
        "(?i)(\\w+\\.production_year)\\s*(?:BETWEEN\\s+(\\d+)\\s+AND\\s+(\\d+)|=\\s*(\\d+))");
    private static final Pattern IDS = Pattern.compile(
        "(?i)(\\w+\\.id)\\s*>=\\s*(\\d+)\\s+AND\\s+\\1\\s*<\\s*(\\d+)");

    static QueryRange parse(String sql) {
        var year = YEAR.matcher(sql);
        if (year.find()) {
            long low = Long.parseLong(year.group(4) == null ? year.group(2) : year.group(4));
            long high = year.group(4) == null ? Long.parseLong(year.group(3)) : low;
            return new QueryRange(sql.substring(0, year.start()) + year.group(1) + " ?"
                + sql.substring(year.end()), low, high);
        }
        var ids = IDS.matcher(sql);
        if (ids.find()) {
            return new QueryRange(sql.substring(0, ids.start()) + ids.group(1) + " ?"
                + sql.substring(ids.end()), Long.parseLong(ids.group(2)), Long.parseLong(ids.group(3)) - 1);
        }
        return null;
    }
}
