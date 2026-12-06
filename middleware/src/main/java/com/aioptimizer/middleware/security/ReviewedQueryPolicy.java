package com.aioptimizer.middleware.security;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Restrict the public query runner to reviewed SQL with unsigned integer slots. */
final class ReviewedQueryPolicy {
    private static final Pattern TOKEN = Pattern.compile(
        "[ \\t\\r\\n]+|[A-Za-z_][A-Za-z_0-9]*|[0-9]+|>=|[=<>.,();]");
    private static final Map<String, String> TEMPLATES = loadTemplates();

    private static Map<String, String> loadTemplates() {
        var source = Objects.requireNonNull(
            ReviewedQueryPolicy.class.getResourceAsStream("/reviewed-queries.sql"));
        Map<String, String> definitions = new HashMap<>();
        try (var lines = new BufferedReader(new InputStreamReader(source, StandardCharsets.UTF_8))) {
            lines.lines().filter(s -> !s.isBlank()).forEach(template -> {
                // A representative integer gives the same shape as a runtime value.
                var shape = parse(template.replace("?", "0"));
                if (shape.values().size() != template.chars().filter(c -> c == '?').count()
                        || definitions.putIfAbsent(shape.key(), template) != null) {
                    throw new IllegalStateException("Invalid or duplicate reviewed SQL template.");
                }
            });
        } catch (java.io.IOException error) {
            throw new IllegalStateException("Cannot read reviewed SQL templates.", error);
        }
        return Map.copyOf(definitions);
    }

    static String prepare(String sql) {
        Shape input = parse(sql);
        String template = TEMPLATES.get(input.key());
        if (template == null) throw denied();
        String[] fragments = template.split("\\?", -1);
        var result = new StringBuilder(fragments[0]);
        for (int i = 0; i < input.values().size(); i++) {
            result.append(input.values().get(i)).append(fragments[i + 1]);
        }
        return result.toString();
    }

    private static Shape parse(String sql) {
        if (sql == null || sql.length() > 8192) throw denied();
        List<String> tokens = new ArrayList<>();
        List<Integer> values = new ArrayList<>();
        Matcher matcher = TOKEN.matcher(sql);
        int end = 0;
        while (matcher.find()) {
            if (matcher.start() != end) throw denied();
            end = matcher.end();
            String token = matcher.group().toLowerCase(Locale.ROOT);
            if (token.isBlank()) continue;
            if (Character.isDigit(token.charAt(0)) && !"limit".equals(tokens.isEmpty() ? "" : tokens.getLast())) {
                try {
                    values.add(Integer.valueOf(token));
                } catch (NumberFormatException outOfRange) {
                    throw denied();
                }
                token = "?";
            }
            tokens.add(token);
        }
        if (end != sql.length()) throw denied();
        if (!tokens.isEmpty() && ";".equals(tokens.getLast())) tokens.removeLast();
        return new Shape(String.join(" ", tokens), values);
    }

    private static SecurityException denied() {
        return new SecurityException("Query does not match a reviewed workload template.");
    }

    private record Shape(String key, List<Integer> values) { }
}
