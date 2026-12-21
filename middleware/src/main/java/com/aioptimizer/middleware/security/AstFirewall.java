package com.aioptimizer.middleware.security;

import net.sf.jsqlparser.JSQLParserException;
import net.sf.jsqlparser.parser.CCJSqlParserUtil;
import net.sf.jsqlparser.statement.select.Select;
import net.sf.jsqlparser.statement.select.PlainSelect;
import net.sf.jsqlparser.statement.select.FromItem;
import net.sf.jsqlparser.schema.Table;
import net.sf.jsqlparser.statement.Statement;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;
import org.springframework.stereotype.Service;
import org.springframework.beans.factory.annotation.Value;

@Service
public class AstFirewall {
    @Value("${optimizer.security.reviewed-templates-only:true}")
    private boolean reviewedTemplatesOnly = true;

    public boolean inspectQuery(String rawSql) {
        prepareQuery(rawSql);
        return true;
    }

    public String prepareQuery(String rawSql) {
        if (rawSql == null || rawSql.length() > 8192) {
            throw new SecurityException("Blocked: missing SQL or query exceeds 8192 characters.");
        }
        String sql = reviewedTemplatesOnly ? ReviewedQueryPolicy.prepare(rawSql) : rawSql;
        try {
            Statement statement = CCJSqlParserUtil.parse(sql);

            if (!(statement instanceof Select select)){
                throw new SecurityException("Blocked: Only SELECT queries are allowed.");
            }
            if (!reviewedTemplatesOnly) checkDemoSelect(sql, select);

            String upperSql = sql.toUpperCase(java.util.Locale.ROOT);
            if (upperSql.contains("1=1") || upperSql.contains("1 = 1") || upperSql.contains("OR TRUE")){
                throw new SecurityException("Blocked: Tautology detected (Possible SQL Injection).");
            }

            return sql;
        }catch (JSQLParserException e){
            throw new SecurityException("Blocked: Malformed SQL syntax.");
        }
    }

    // Free-form demo mode can return rows. Keep its scope to simple IMDb SELECTs.
    private static final Set<String> MOVIE_TABLES = Set.of(
        "aka_name", "aka_title", "cast_info", "char_name", "comp_cast_type", "company_name",
        "company_type", "complete_cast", "info_type", "keyword", "kind_type", "link_type",
        "movie_companies", "movie_info", "movie_info_idx", "movie_keyword", "movie_link",
        "name", "person_info", "role_type", "title");
    private static final Pattern LITERAL = Pattern.compile("'(?:''|[^'])*+'");
    private static final Pattern SELECT = Pattern.compile("\\bselect\\b");
    private static final Pattern CALL = Pattern.compile("([a-z_][a-z_0-9]*)\\s*\\(");
    private static final Set<String> PARENTHESES = Set.of("min", "max", "avg", "sum", "count",
        "lower", "upper", "coalesce", "in", "and", "or", "not", "where", "on", "having", "distinct");

    private static void checkDemoSelect(String sql, Select select) {
        String code = LITERAL.matcher(sql.strip().replaceFirst(";$", "")).replaceAll("?").toLowerCase(Locale.ROOT);
        if (!(select.getSelectBody() instanceof PlainSelect query) || select.getWithItemsList() != null
                || query.getIntoTables() != null || query.isForUpdate() || code.contains(";")
                || code.contains("/*") || code.contains("--") || code.contains("\"") || code.contains("'")
                || code.contains("$") || code.contains(":") || code.contains("\\")
                || SELECT.matcher(code).results().count() != 1) {
            throw new SecurityException("Blocked: use a single IMDb SELECT without comments or subqueries.");
        }
        var calls = CALL.matcher(code);
        while (calls.find()) {
            if (!PARENTHESES.contains(calls.group(1)) || code.substring(0, calls.start()).stripTrailing().endsWith(".")) {
                throw new SecurityException("Blocked: unsupported function in demo mode.");
            }
        }
        requireMovieTable(query.getFromItem());
        if (query.getJoins() != null) query.getJoins().forEach(join -> requireMovieTable(join.getRightItem()));
    }

    private static void requireMovieTable(FromItem source) {
        if (!(source instanceof Table table) || table.getSchemaName() != null
                || !MOVIE_TABLES.contains(table.getName().toLowerCase(Locale.ROOT))) {
            throw new SecurityException("Blocked: demo mode only supports IMDb tables.");
        }
    }
}
