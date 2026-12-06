package com.aioptimizer.middleware.security;

import net.sf.jsqlparser.JSQLParserException;
import net.sf.jsqlparser.parser.CCJSqlParserUtil;
import net.sf.jsqlparser.statement.select.Select;
import net.sf.jsqlparser.statement.Statement;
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
        String sql = reviewedTemplatesOnly ? ReviewedQueryPolicy.prepare(rawSql) : rawSql;
        try {
            Statement statement = CCJSqlParserUtil.parse(sql);

            if (!(statement instanceof Select)){
                throw new SecurityException("Blocked: Only SELECT queries are allowed.");
            }

            String upperSql = sql.toUpperCase(java.util.Locale.ROOT);
            if (upperSql.contains("1=1") || upperSql.contains("1 = 1") || upperSql.contains("OR TRUE")){
                throw new SecurityException("Blocked: Tautology detected (Possible SQL Injection).");
            }

            return sql;
        }catch (JSQLParserException e){
            throw new SecurityException("Blocked: Malformed SQL syntax.");
        }
    }
}
