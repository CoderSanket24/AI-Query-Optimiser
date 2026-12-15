package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.config.GuardProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.nio.file.Path;
import java.util.concurrent.ConcurrentHashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
public class PlanCostGuard {

    private static final Logger log = LoggerFactory.getLogger(PlanCostGuard.class);
    private static final Pattern TOTAL_COST = Pattern.compile("\\\"Total Cost\\\"\\s*:\\s*([0-9.eE+-]+)");

    private final DataSource dataSource;
    private final GuardProperties properties;
    private final Map<String, String> suspended = new ConcurrentHashMap<>();

    public PlanCostGuard(DataSource dataSource, GuardProperties properties) {
        this.dataSource = dataSource;
        this.properties = properties;
    }

    public Decision evaluate(String originalSql, String hintedSql) {
        if (originalSql == null || hintedSql == null || originalSql.equals(hintedSql)) {
            return new Decision(false, null, "identical_sql");
        }
        if (!properties.isEnabled()) return new Decision(false, null, "disabled");

        try {
            if (properties.getMode() == GuardProperties.Mode.MEASURED) {
                return measured(originalSql, hintedSql, () -> {
                    try (Connection connection = dataSource.getConnection()) {
                        return PlanProfile.inspect(sql -> PlanProfile.jdbc(connection, sql, 2),
                                originalSql, hintedSql);
                    }
                });
            }
            return evaluateCosts(originalSql, hintedSql);
        } catch (Exception exception) {
            log.warn("Planner guard failed; vetoing hinted SQL", exception);
            return new Decision(true, null, "error");
        }
    }

    Decision measured(String sql, String hint, java.util.concurrent.Callable<PlanProfile.Plans> inspect)
            throws Exception {
        String key = PlanProfile.key(sql, hint);
        var profile = PlanProfile.read(Path.of(properties.getProfileDirectory()), key);
        if (profile == null) return new Decision(true, null, "unprofiled");
        if (profile.suspendedAfterMs() != null || profile.measuredAt().equals(suspended.get(key))) {
            return new Decision(true, null, "profile_suspended");
        }
        if (!profile.qualifies()) return new Decision(true, null, "unproven", profile);
        var current = inspect.call();
        if (!profile.plans().equals(current)) return new Decision(true, current.costRatio(), "profile_stale");
        return new Decision(false, current.costRatio(), "measured_faster", profile);
    }

    /** Retire a failing profile for subsequent requests. Never retry the current request. */
    public boolean observe(Decision decision, long callMs) {
        var profile = decision.profile();
        if (decision.vetoed() || profile == null || !profile.shouldSuspend(callMs)) return false;
        suspended.put(profile.key(), profile.measuredAt());
        try {
            var dir = Path.of(properties.getProfileDirectory());
            if (profile.equals(PlanProfile.read(dir, profile.key()))) {
                new PlanProfile(profile.key(), profile.measuredAt(), profile.plans(),
                        profile.timeoutMs(), profile.pairs(), callMs).save(dir);
            }
            suspended.remove(profile.key(), profile.measuredAt());
        } catch (Exception e) {
            log.warn("Could only suspend the measured plan in memory", e);
        }
        return true;
    }

    private Decision evaluateCosts(String originalSql, String hintedSql) throws Exception {
        try (Connection connection = dataSource.getConnection()) {
            double originalCost = explainCost(connection, originalSql);
            double hintedCost = explainCost(connection, hintedSql);
            if (!Double.isFinite(originalCost) || originalCost <= 0.0
                    || !Double.isFinite(hintedCost) || hintedCost < 0.0) {
                throw new IllegalStateException("EXPLAIN returned invalid total cost");
            }
            double ratio = hintedCost / originalCost;
            boolean vetoed = ratio > properties.getCostRatio();
            return new Decision(vetoed, ratio, vetoed ? "cost_ratio_exceeded" : "allowed");
        }
    }

    private static double explainCost(Connection connection, String sql) throws Exception {
        try (Statement statement = connection.createStatement()) {
            statement.setQueryTimeout(2);
            try (ResultSet resultSet = statement.executeQuery("EXPLAIN (FORMAT JSON) " + sql)) {
                if (!resultSet.next()) throw new IllegalStateException("EXPLAIN returned no plan");
                String plan = resultSet.getString(1);
                Matcher matcher = TOTAL_COST.matcher(plan);
                if (!matcher.find()) throw new IllegalStateException("EXPLAIN plan omitted Total Cost");
                return Double.parseDouble(matcher.group(1));
            }
        }
    }

    public record Decision(boolean vetoed, Double costRatio, String reason, PlanProfile profile) {
        public Decision(boolean vetoed, Double costRatio, String reason) {
            this(vetoed, costRatio, reason, null);
        }
        public int measuredPairs() { return profile == null ? 0 : profile.pairs().size(); }
    }
}
