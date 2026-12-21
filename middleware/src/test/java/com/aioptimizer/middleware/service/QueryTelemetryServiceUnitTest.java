package com.aioptimizer.middleware.service;

import java.sql.*;
import javax.sql.DataSource;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.util.ReflectionTestUtils;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class QueryTelemetryServiceUnitTest {
    private final QueryTelemetryService service = new QueryTelemetryService();
    private final DataSource source = mock(DataSource.class);
    private final Connection connection = mock(Connection.class);
    private final Statement before = mock(Statement.class);
    private final Statement query = mock(Statement.class);
    private final Statement after = mock(Statement.class);
    private static final String SQL = "SELECT 1";

    @BeforeEach void setup() throws Exception {
        var template = mock(JdbcTemplate.class);
        when(template.queryForObject(anyString(), eq(Integer.class))).thenReturn(4);
        ReflectionTestUtils.setField(service, "jdbcTemplate", template);
        ReflectionTestUtils.setField(service, "dataSource", source);
        when(source.getConnection()).thenReturn(connection);
        when(connection.createStatement()).thenReturn(before, query, after);
        var initial = counter(10);
        var last = counter(14);
        when(before.executeQuery(anyString())).thenReturn(initial);
        when(after.executeQuery(anyString())).thenReturn(last);
        var rows = mock(ResultSet.class);
        when(rows.getMetaData()).thenReturn(mock(ResultSetMetaData.class));
        when(query.executeQuery(SQL)).thenReturn(rows);
    }

    private ResultSet counter(long blocks) throws SQLException {
        var rs = mock(ResultSet.class);
        when(rs.next()).thenReturn(true);
        when(rs.getLong(1)).thenReturn(blocks);
        return rs;
    }

    @Test void executesRawSqlOnceAndReleasesOneConnection() throws Exception {
        var result = service.executeAndTrack(SQL);
        verify(source).getConnection();
        var order = inOrder(connection, query);
        order.verify(connection).setAutoCommit(false);
        order.verify(query).execute("SET TRANSACTION READ ONLY");
        order.verify(query).execute("SET LOCAL statement_timeout = '50000ms'");
        order.verify(query).setFetchSize(32);
        order.verify(query).setMaxRows(101);
        order.verify(query).executeQuery(SQL);
        order.verify(query).close();
        order.verify(connection).rollback();
        order.verify(connection).setAutoCommit(true);
        order.verify(connection).close();
        verifyNoMoreInteractions(query);
        assertEquals("ok", result.status);
        assertEquals(4, result.activeConnections);
        assertEquals(10, result.blksReadBefore);
        assertEquals(14, result.blksReadAfter);
        assertEquals(Math.round(result.executeMs + result.fetchMs), result.execTimeMs);
        assertEquals(result.waitTimeMs + result.execTimeMs, result.latencyMs);
    }

    @ParameterizedTest @ValueSource(strings = {"57014", "22012"})
    void rollsBackAfterCancellationOrFailure(String state) throws Exception {
        when(query.executeQuery(SQL)).thenThrow(new SQLException("private", state));
        var result = service.executeAndTrack(SQL);
        assertEquals(state.equals("57014") ? "timeout" : "failed", result.status);
        assertEquals(-1, result.execTimeMs);
        assertNull(result.resultSet);
        verify(connection).rollback();
        verify(connection).setAutoCommit(true);
        verify(connection).close();
    }

    @ParameterizedTest @ValueSource(booleans = {true, false})
    void failedRollbackAbortsAndClosesInsteadOfReusingConnection(boolean timeout) throws Exception {
        if (timeout) when(query.executeQuery(SQL)).thenThrow(new SQLException("cancel", "57014"));
        doThrow(new SQLException("rollback")).when(connection).rollback();
        assertThrows(SQLException.class, () -> service.executeAndTrack(SQL));
        verify(connection).abort(any());
        verify(connection, never()).setAutoCommit(true);
        verify(connection).close();
    }

    @ParameterizedTest @ValueSource(booleans = {true, false})
    void statsAreOptional(boolean failBefore) throws Exception {
        when((failBefore ? before : after).executeQuery(anyString())).thenThrow(new SQLException("stats"));
        var result = service.executeAndTrack(SQL);
        assertEquals(failBefore ? 0 : 10, result.blksReadBefore);
        assertEquals(failBefore ? 14 : 0, result.blksReadAfter);
        assertEquals("ok", result.status);
        verify(connection).rollback();
        verify(connection).close();
    }

    @Test void statsDelayIsOutsideJdbcTime() throws Exception {
        when(before.executeQuery(anyString())).thenAnswer(call -> {
            Thread.sleep(120);
            return counter(15);
        });
        var result = service.executeAndTrack(SQL);
        assertTrue(result.blksBeforeQueryMs >= 100);
        assertTrue(result.jdbcMs() < result.blksBeforeQueryMs);
    }
}
