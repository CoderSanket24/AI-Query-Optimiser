package com.aioptimizer.middleware.service;

import net.sf.jsqlparser.expression.Expression;
import org.junit.jupiter.api.Test;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

class FilterEstimatorTest {

    private final FilterEstimator estimator = new FilterEstimator(null);

    @Test
    void keepsSingleAliasFilter() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a WHERE a.production_year = 1990",
                refs(ref("a", "title")));

        assertEquals(1, filters.size());
        assertTrue(filters.get("a").toString().contains("production_year"));
    }

    @Test
    void combinesTwoAndedFiltersForOneAlias() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a WHERE a.production_year = 1990 AND a.kind_id = 1",
                refs(ref("a", "title")));

        assertEquals(1, filters.size());
        assertTrue(filters.get("a").toString().contains("AND"));
        assertTrue(filters.get("a").toString().contains("production_year"));
        assertTrue(filters.get("a").toString().contains("kind_id"));
    }

    @Test
    void groupsFiltersForTwoAliasesSeparately() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a JOIN name b ON a.id = b.id WHERE a.production_year = 1990 AND b.name = 'Ada'",
                refs(ref("a", "title"), ref("b", "name")));

        assertEquals(2, filters.size());
        assertTrue(filters.get("a").toString().contains("production_year"));
        assertFalse(filters.get("a").toString().contains("name"));
        assertTrue(filters.get("b").toString().contains("name"));
        assertFalse(filters.get("b").toString().contains("production_year"));
    }

    @Test
    void unwrapsNestedParenthesesAroundTopLevelAnd() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a JOIN name b ON a.id = b.id WHERE ((a.x = 1 AND b.y = 2))",
                refs(ref("a", "title"), ref("b", "name")));

        assertEquals(2, filters.size());
        assertTrue(filters.get("a").toString().contains("a.x"));
        assertTrue(filters.get("b").toString().contains("b.y"));
    }

    @Test
    void dropsOrAcrossAliasesAsOneConjunct() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a JOIN name b ON a.id = b.id WHERE a.x = 1 OR b.y = 2",
                refs(ref("a", "title"), ref("b", "name")));

        assertTrue(filters.isEmpty());
    }

    @Test
    void keepsSameAliasOrAsOneConjunct() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a WHERE a.x = 1 OR a.y = 2",
                refs(ref("a", "title")));

        assertEquals(1, filters.size());
        assertTrue(filters.get("a").toString().contains("OR"));
        assertTrue(filters.get("a").toString().contains("a.x"));
        assertTrue(filters.get("a").toString().contains("a.y"));
    }

    @Test
    void dropsFunctionCalls() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a WHERE lower(a.title) = 'x'",
                refs(ref("a", "title")));

        assertTrue(filters.isEmpty());
    }

    @Test
    void dropsSubqueries() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a WHERE a.id IN (SELECT b.id FROM name b)",
                refs(ref("a", "title")));

        assertTrue(filters.isEmpty());
    }

    @Test
    void dropsUnqualifiedColumnsInJoin() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a JOIN name b ON a.id = b.id WHERE id > 1",
                refs(ref("a", "title"), ref("b", "name")));

        assertTrue(filters.isEmpty());
    }

    @Test
    void noWhereProducesNoFilters() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM title a", refs(ref("a", "title")));

        assertTrue(filters.isEmpty());
    }

    @Test
    void selfJoinFiltersKeepDistinctAliases() {
        Map<String, Expression> filters = estimator.splitWhere(
                "SELECT * FROM orders a JOIN orders b ON a.id = b.parent_id WHERE a.status = 1 AND b.status = 2",
                refs(ref("a", "orders"), ref("b", "orders")));

        assertEquals(2, filters.size());
        assertTrue(filters.get("a").toString().contains("a.status"));
        assertTrue(filters.get("b").toString().contains("b.status"));
    }

    @Test
    void nonSelectProducesNoFilters() {
        Map<String, Expression> filters = estimator.splitWhere(
                "UPDATE title SET production_year = 1990 WHERE id = 1",
                refs(ref("title", "title")));

        assertTrue(filters.isEmpty());
    }

    private static QueryFeatureExtractor.TableRef ref(String alias, String realName) {
        return new QueryFeatureExtractor.TableRef(alias, realName);
    }

    private static List<QueryFeatureExtractor.TableRef> refs(QueryFeatureExtractor.TableRef... refs) {
        return Collections.unmodifiableList(Arrays.asList(refs));
    }
}
