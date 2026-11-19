package com.aioptimizer.middleware.service;

import net.sf.jsqlparser.expression.Expression;
import net.sf.jsqlparser.expression.ExpressionVisitorAdapter;
import net.sf.jsqlparser.expression.Function;
import net.sf.jsqlparser.expression.Parenthesis;
import net.sf.jsqlparser.expression.operators.conditional.AndExpression;
import net.sf.jsqlparser.expression.operators.conditional.OrExpression;
import net.sf.jsqlparser.parser.CCJSqlParserUtil;
import net.sf.jsqlparser.schema.Column;
import net.sf.jsqlparser.schema.Table;
import net.sf.jsqlparser.statement.Statement;
import net.sf.jsqlparser.statement.select.PlainSelect;
import net.sf.jsqlparser.statement.select.Select;
import net.sf.jsqlparser.statement.select.SelectBody;
import net.sf.jsqlparser.statement.select.SubSelect;
import net.sf.jsqlparser.statement.select.FromItem;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.ResultSet;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

@Service
public class FilterEstimator {

    private static final Logger log = LoggerFactory.getLogger(FilterEstimator.class);
    private static final Pattern SAFE_IDENTIFIER = Pattern.compile("^[A-Za-z_][A-Za-z0-9_]*$");
    private static final Pattern PLAN_ROWS = Pattern.compile("\\\"Plan Rows\\\"\\s*:\\s*(\\d+)");

    private final DataSource dataSource;

    public FilterEstimator(DataSource dataSource) {
        this.dataSource = dataSource;
    }

    /** Estimate filtered Plan Rows for safe, alias-local WHERE predicates. */
    public Map<String, Double> estimate(String sql, List<QueryFeatureExtractor.TableRef> refs) {
        if (sql == null || refs == null || refs.isEmpty()) return Collections.emptyMap();

        Map<String, Expression> filters = splitWhere(sql, refs);
        if (filters.isEmpty()) return Collections.emptyMap();

        Map<String, Double> estimates = new LinkedHashMap<>();
        try (Connection connection = dataSource.getConnection()) {
            for (QueryFeatureExtractor.TableRef ref : refs) {
                Expression expression = filters.get(ref.alias);
                if (expression == null) continue;

                String explainSql = buildSingleTableSql(ref, expression);
                if (explainSql == null) continue;

                try (java.sql.Statement statement = connection.createStatement()) {
                    statement.setQueryTimeout(2);
                    try (ResultSet resultSet = statement.executeQuery("EXPLAIN (FORMAT JSON) " + explainSql)) {
                        if (!resultSet.next()) {
                            log.warn("Filter estimate returned no plan rows for alias {}", ref.alias);
                            continue;
                        }
                        Object jsonValue = resultSet.getObject(1);
                        java.util.regex.Matcher planRows = PLAN_ROWS.matcher(jsonValue.toString());
                        if (planRows.find()) {
                            estimates.put(ref.alias, Double.parseDouble(planRows.group(1)));
                        } else {
                            log.warn("Filter estimate plan omitted Plan Rows for alias {}", ref.alias);
                        }
                    }
                } catch (Exception aliasException) {
                    log.warn("Filter estimate failed for alias {}", ref.alias, aliasException);
                }
            }
        } catch (Exception connectionException) {
            log.warn("Could not acquire or release a connection for filter estimates", connectionException);
            return Collections.emptyMap();
        }
        return estimates;
    }

    /** Package-visible pure AST splitter so its safety rules can be tested without a database. */
    Map<String, Expression> splitWhere(String sql, List<QueryFeatureExtractor.TableRef> refs) {
        try {
            Statement parsed = CCJSqlParserUtil.parse(sql);
            if (!(parsed instanceof Select)) return Collections.emptyMap();
            SelectBody body = ((Select) parsed).getSelectBody();
            if (!(body instanceof PlainSelect)) return Collections.emptyMap();

            PlainSelect plainSelect = (PlainSelect) body;
            Expression where = plainSelect.getWhere();
            if (where == null) return Collections.emptyMap();

            List<Expression> conjuncts = new ArrayList<>();
            flattenTopLevelAnd(where, conjuncts);

            Set<String> knownAliases = new LinkedHashSet<>();
            for (QueryFeatureExtractor.TableRef ref : refs) knownAliases.add(ref.alias);

            Map<String, Expression> grouped = new LinkedHashMap<>();
            for (Expression conjunct : conjuncts) {
                ColumnUse use = collectColumnUse(conjunct);
                if (use.hasFunction || use.hasSubSelect) continue;
                if (use.hasUnqualifiedColumn && refs.size() != 1) continue;
                if (use.hasUnqualifiedColumn && refs.size() == 1) {
                    use.aliases.add(refs.get(0).alias);
                }
                if (use.aliases.size() != 1) continue;

                String alias = use.aliases.iterator().next();
                if (!knownAliases.contains(alias)) continue;
                Expression prior = grouped.get(alias);
                if (prior == null) {
                    grouped.put(alias, conjunct);
                } else {
                    Expression left = prior instanceof OrExpression ? new Parenthesis(prior) : prior;
                    Expression right = conjunct instanceof OrExpression ? new Parenthesis(conjunct) : conjunct;
                    grouped.put(alias, new AndExpression(left, right));
                }
            }
            return grouped;
        } catch (Exception parseException) {
            log.warn("Could not split WHERE predicates for filter estimates", parseException);
            return Collections.emptyMap();
        }
    }

    private static void flattenTopLevelAnd(Expression expression, List<Expression> out) {
        Expression current = unwrapParenthesesAroundAnd(expression);
        if (current instanceof AndExpression) {
            AndExpression and = (AndExpression) current;
            flattenTopLevelAnd(and.getLeftExpression(), out);
            flattenTopLevelAnd(and.getRightExpression(), out);
        } else {
            out.add(current);
        }
    }

    private static Expression unwrapParenthesesAroundAnd(Expression expression) {
        if (!(expression instanceof Parenthesis)) return expression;
        Expression nested = ((Parenthesis) expression).getExpression();
        Expression unwrapped = unwrapParenthesesAroundAnd(nested);
        return unwrapped instanceof AndExpression ? unwrapped : expression;
    }

    private static ColumnUse collectColumnUse(Expression expression) {
        ColumnUse use = new ColumnUse();
        expression.accept(new ExpressionVisitorAdapter() {
            @Override
            public void visit(Column column) {
                if (column.getTable() == null || column.getTable().getName() == null
                        || column.getTable().getName().isEmpty()) {
                    use.hasUnqualifiedColumn = true;
                } else {
                    use.aliases.add(column.getTable().getName());
                }
            }

            @Override
            public void visit(Function function) {
                use.hasFunction = true;
            }

            @Override
            public void visit(SubSelect subSelect) {
                use.hasSubSelect = true;
            }
        });
        return use;
    }

    private static String buildSingleTableSql(QueryFeatureExtractor.TableRef ref, Expression expression) {
        if (!SAFE_IDENTIFIER.matcher(ref.realName).matches()
                || !SAFE_IDENTIFIER.matcher(ref.alias).matches()) return null;

        String generated = "SELECT * FROM " + ref.realName + " " + ref.alias + " WHERE " + expression;
        if (generated.contains(";") || generated.contains("--") || generated.contains("/*")) return null;
        try {
            Statement reparsed = CCJSqlParserUtil.parse(generated);
            if (!(reparsed instanceof Select)) return null;
            SelectBody body = ((Select) reparsed).getSelectBody();
            if (!(body instanceof PlainSelect)) return null;
            PlainSelect plainSelect = (PlainSelect) body;
            FromItem from = plainSelect.getFromItem();
            if (!(from instanceof Table) || (plainSelect.getJoins() != null && !plainSelect.getJoins().isEmpty())) {
                return null;
            }
            return generated;
        } catch (Exception parseException) {
            log.warn("Generated single-table filter query did not reparse for alias {}", ref.alias, parseException);
            return null;
        }
    }

    private static final class ColumnUse {
        private final Set<String> aliases = new LinkedHashSet<>();
        private boolean hasUnqualifiedColumn;
        private boolean hasFunction;
        private boolean hasSubSelect;
    }
}
