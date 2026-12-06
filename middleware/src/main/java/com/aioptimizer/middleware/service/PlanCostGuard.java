package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.config.GuardProperties;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
public class PlanCostGuard {

    private static final Logger log = LoggerFactory.getLogger(PlanCostGuard.class);
    private static final Pattern TOTAL_COST = Pattern.compile("\\\"Total Cost\\\"\\s*:\\s*([0-9.eE+-]+)");

    private final DataSource dataSource;
    private final GuardProperties properties;

    public PlanCostGuard(DataSource dataSource, GuardProperties properties) {
        this.dataSource = dataSource;
        this.properties = properties;
    }

    public Decision evaluate(String originalSql, String hintedSql) {
        if (originalSql == null || hintedSql == null || originalSql.equals(hintedSql)) {
            return new Decision(false, null, "identical_sql");
        }
        if (!properties.isEnabled()) return new Decision(false, null, "disabled");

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
        } catch (Exception exception) {
            log.warn("Planner cost guard failed; vetoing hinted SQL", exception);
            return new Decision(true, null, "error");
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

    public record Decision(boolean vetoed, Double costRatio, String reason) { }
}
