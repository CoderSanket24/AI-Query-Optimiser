package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.config.GuardProperties;
import org.junit.jupiter.api.Test;

import javax.sql.DataSource;
import java.lang.reflect.Proxy;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

class PlanCostGuardTest {

    private static final String ORIGINAL = "SELECT * FROM title t";
    private static final String HINTED = "/*+ Leading(t) */ SELECT * FROM title t";

    @Test
    void allowsCostBelowThreshold() {
        PlanCostGuard.Decision result = guard(100.0, 119.0).evaluate(ORIGINAL, HINTED);
        assertFalse(result.vetoed());
        assertEquals(1.19, result.costRatio(), 1e-9);
    }

    @Test
    void allowsCostEqualToThreshold() {
        PlanCostGuard.Decision result = guard(100.0, 120.0).evaluate(ORIGINAL, HINTED);
        assertFalse(result.vetoed());
        assertEquals(1.2, result.costRatio(), 1e-9);
    }

    @Test
    void vetoesCostAboveThreshold() {
        PlanCostGuard.Decision result = guard(100.0, 121.0).evaluate(ORIGINAL, HINTED);
        assertTrue(result.vetoed());
        assertEquals(1.21, result.costRatio(), 1e-9);
    }

    @Test
    void identicalSqlSkipsConnectionBorrow() {
        AtomicInteger borrows = new AtomicInteger();
        PlanCostGuard guard = new PlanCostGuard(dataSource(borrows, new double[]{100, 100}, false), properties());
        PlanCostGuard.Decision result = guard.evaluate(ORIGINAL, ORIGINAL);
        assertFalse(result.vetoed());
        assertEquals("identical_sql", result.reason());
        assertEquals(0, borrows.get());
    }

    @Test
    void explainErrorVetoesAndUsesOneConnection() {
        AtomicInteger borrows = new AtomicInteger();
        PlanCostGuard guard = new PlanCostGuard(dataSource(borrows, new double[]{100, 0}, true), properties());
        PlanCostGuard.Decision result = guard.evaluate(ORIGINAL, HINTED);
        assertTrue(result.vetoed());
        assertEquals("error", result.reason());
        assertEquals(1, borrows.get());
    }

    private static PlanCostGuard guard(double originalCost, double hintedCost) {
        AtomicInteger borrows = new AtomicInteger();
        return new PlanCostGuard(dataSource(borrows, new double[]{originalCost, hintedCost}, false), properties());
    }

    private static GuardProperties properties() {
        GuardProperties properties = new GuardProperties();
        properties.setMode(GuardProperties.Mode.COST);
        return properties;
    }

    private static DataSource dataSource(AtomicInteger borrows, double[] costs, boolean failSecond) {
        AtomicInteger statements = new AtomicInteger();
        Connection connection = proxy(Connection.class, (proxy, method, args) -> {
            if (method.getName().equals("createStatement")) {
                int index = statements.getAndIncrement();
                return statement(index, costs, failSecond);
            }
            return defaultValue(method.getReturnType());
        });
        return proxy(DataSource.class, (proxy, method, args) -> {
            if (method.getName().equals("getConnection")) {
                borrows.incrementAndGet();
                return connection;
            }
            return defaultValue(method.getReturnType());
        });
    }

    private static Statement statement(int index, double[] costs, boolean failSecond) {
        return proxy(Statement.class, (proxy, method, args) -> {
            if (method.getName().equals("executeQuery")) {
                if (failSecond && index == 1) throw new java.sql.SQLException("stub EXPLAIN error");
                String json = "[{\"Plan\":{\"Total Cost\":" + costs[index] + "}}]";
                AtomicInteger next = new AtomicInteger();
                return proxy(ResultSet.class, (resultProxy, resultMethod, resultArgs) -> {
                    if (resultMethod.getName().equals("next")) return next.getAndIncrement() == 0;
                    if (resultMethod.getName().equals("getString")) return json;
                    return defaultValue(resultMethod.getReturnType());
                });
            }
            return defaultValue(method.getReturnType());
        });
    }

    @SuppressWarnings("unchecked")
    private static <T> T proxy(Class<T> type, java.lang.reflect.InvocationHandler handler) {
        return (T) Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[]{type}, handler);
    }

    private static Object defaultValue(Class<?> type) {
        if (!type.isPrimitive() || type == void.class) return null;
        if (type == boolean.class) return false;
        if (type == byte.class) return (byte) 0;
        if (type == short.class) return (short) 0;
        if (type == int.class) return 0;
        if (type == long.class) return 0L;
        if (type == float.class) return 0f;
        if (type == double.class) return 0d;
        if (type == char.class) return '\0';
        return null;
    }
}
