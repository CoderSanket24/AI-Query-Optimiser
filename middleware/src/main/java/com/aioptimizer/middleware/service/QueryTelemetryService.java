package com.aioptimizer.middleware.service;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import javax.sql.DataSource;
import java.sql.*;
import java.util.ArrayList;
import java.util.List;

/** One read-only JDBC execution for both the default planner and the guarded optimizer. */
@Service
public class QueryTelemetryService {
    public static final long EXEC_TIME_MISSING = -1L;
    public static final int STATEMENT_TIMEOUT_MS = 50_000;
    private static final int ROW_LIMIT = 100;
    private static final int COLUMN_LIMIT = 64;
    private static final int CELL_LIMIT = 4096;
    private static final int TEXT_BUDGET = 262144;

    @Autowired private JdbcTemplate jdbcTemplate;
    @Autowired private DataSource dataSource;

    public TelemetryResult executeAndTrack(String finalSql) throws SQLException {
        long start = System.nanoTime();
        Integer active = jdbcTemplate.queryForObject(
            "SELECT count(*) FROM pg_stat_activity WHERE state = 'active';", Integer.class);
        double activeMs = elapsed(start);
        long wait = System.nanoTime();
        try (Connection conn = dataSource.getConnection()) {
            double waitMs = elapsed(wait);
            var result = new TelemetryResult(0, EXEC_TIME_MISSING, (long) waitMs, active, 0, 0);
            result.activeConnQueryMs = activeMs;
            result.poolWaitMs = waitMs;
            long before = System.nanoTime();
            result.blksReadBefore = queryBlksRead(conn);
            result.blksBeforeQueryMs = elapsed(before);

            // PostgreSQL cursors and SET LOCAL both require a transaction.
            long setup = System.nanoTime();
            conn.setAutoCommit(false);
            try (Statement stmt = conn.createStatement()) {
                stmt.execute("SET TRANSACTION READ ONLY");
                stmt.execute("SET LOCAL statement_timeout = '" + STATEMENT_TIMEOUT_MS + "ms'");
                stmt.setFetchSize(32);
                stmt.setMaxRows(ROW_LIMIT + 1);
                result.setTimeoutMs = elapsed(setup);
                execute(stmt, finalSql, result);
            } finally {
                long reset = System.nanoTime();
                try {
                    conn.rollback();
                    conn.setAutoCommit(true);
                } catch (SQLException dirty) {
                    try {
                        conn.abort(Runnable::run);
                    } catch (SQLException failure) {
                        dirty.addSuppressed(failure);
                    }
                    throw dirty;
                } finally {
                    result.resetMs = elapsed(reset);
                }
            }

            long after = System.nanoTime();
            result.blksReadAfter = queryBlksRead(conn);
            result.blksAfterQueryMs = elapsed(after);
            result.latencyMs = result.waitTimeMs + Math.max(0, result.execTimeMs);
            return result;
        }
    }

    private static void execute(Statement stmt, String sql, TelemetryResult result) {
        long start = System.nanoTime();
        long firstBatch = 0;
        try {
            try (ResultSet rs = stmt.executeQuery(sql)) {
                firstBatch = System.nanoTime();
                result.resultSet = readRows(rs);
            }
            result.status = "ok";
        } catch (SQLException ex) {
            result.resultSet = null;
            result.status = "57014".equals(ex.getSQLState()) ? "timeout" : "failed";
        } finally {
            long end = System.nanoTime();
            if (firstBatch == 0) firstBatch = end;
            result.executeMs = (firstBatch - start) / 1e6;
            result.fetchMs = (end - firstBatch) / 1e6;
            if (result.resultSet != null) result.execTimeMs = Math.round(result.jdbcMs());
        }
    }

    public record Column(String label, String type) {}
    public record ResultSetData(List<Column> columns, List<List<String>> rows, int limit, boolean truncated) {}

    private static ResultSetData readRows(ResultSet rs) throws SQLException {
        var meta = rs.getMetaData();
        int count = Math.min(meta.getColumnCount(), COLUMN_LIMIT);
        boolean truncated = count < meta.getColumnCount();
        var columns = new ArrayList<Column>(count);
        for (int i = 1; i <= count; i++) {
            columns.add(new Column(meta.getColumnLabel(i), meta.getColumnTypeName(i)));
        }
        var rows = new ArrayList<List<String>>();
        int remaining = TEXT_BUDGET;
        while (rs.next()) {
            if (rows.size() == ROW_LIMIT || remaining == 0) {
                truncated = true;
                break;
            }
            // Positional text preserves duplicate labels, SQL NULL and exact numeric values.
            var row = new ArrayList<String>(count);
            for (int i = 1; i <= count; i++) {
                String value = rs.getString(i);
                int limit = Math.min(CELL_LIMIT, remaining);
                if (value != null) {
                    if (value.length() > limit) {
                        if (limit > 0 && Character.isHighSurrogate(value.charAt(limit - 1))) limit--;
                        value = value.substring(0, limit) + "…";
                        truncated = true;
                    }
                    remaining = Math.max(0, remaining - value.length());
                }
                row.add(value);
            }
            rows.add(row);
        }
        return new ResultSetData(columns, rows, ROW_LIMIT, truncated);
    }

    private static double elapsed(long start) {
        return (System.nanoTime() - start) / 1e6;
    }

    private static long queryBlksRead(Connection conn) {
        try (Statement stmt = conn.createStatement();
             ResultSet rs = stmt.executeQuery(
                 "SELECT blks_read FROM pg_stat_database WHERE datname = current_database()")) {
            return rs.next() ? rs.getLong(1) : 0;
        } catch (SQLException unavailable) {
            return 0;
        }
    }

    public static class TelemetryResult {
        public long latencyMs, execTimeMs, waitTimeMs, blksReadBefore, blksReadAfter;
        public int activeConnections;
        public double activeConnQueryMs, poolWaitMs, setTimeoutMs, blksBeforeQueryMs, blksAfterQueryMs, resetMs;
        public double executeMs, fetchMs;
        public ResultSetData resultSet;
        public String status;

        public double jdbcMs() { return executeMs + fetchMs; }

        public TelemetryResult(long latencyMs, long execTimeMs, long waitTimeMs, int activeConnections,
                               long blksReadBefore, long blksReadAfter) {
            this.latencyMs = latencyMs;
            this.execTimeMs = execTimeMs;
            this.waitTimeMs = waitTimeMs;
            this.activeConnections = activeConnections;
            this.blksReadBefore = blksReadBefore;
            this.blksReadAfter = blksReadAfter;
            this.status = execTimeMs == EXEC_TIME_MISSING ? "failed" : "ok";
        }
    }
}
