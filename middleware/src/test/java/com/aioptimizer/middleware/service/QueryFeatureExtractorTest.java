package com.aioptimizer.middleware.service;

import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.stream.Stream;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class QueryFeatureExtractorTest {

    private final QueryFeatureExtractor extractor = new QueryFeatureExtractor();

    @Test
    void extractsCommaJoinEdgesFromWhereForJobStyleSql() throws Exception {
        QueryFeatureExtractor.ExtractionResult result = extractor.extract(
                "SELECT min(t.title) FROM title AS t, movie_companies AS mc, company_name AS cn " +
                "WHERE t.id = mc.movie_id AND mc.company_id = cn.id " +
                "AND t.production_year BETWEEN 2000 AND 2020");

        assertEquals(List.of("t", "mc", "cn"), result.tableRefs.stream()
                .map(ref -> ref.alias).collect(Collectors.toList()));
        assertEquals(2, result.joinEdges.size());
        assertTrue(result.joinEdges.stream().anyMatch(edge ->
                edge.leftAlias.equals("t") && edge.rightAlias.equals("mc")
                || edge.leftAlias.equals("mc") && edge.rightAlias.equals("t")));
        assertTrue(result.joinEdges.stream().anyMatch(edge ->
                edge.leftAlias.equals("mc") && edge.rightAlias.equals("cn")
                || edge.leftAlias.equals("cn") && edge.rightAlias.equals("mc")));
    }

    @Test
    void retainsExplicitOnEdgesAndIgnoresFilterComparisons() throws Exception {
        QueryFeatureExtractor.ExtractionResult result = extractor.extract(
                "SELECT t.title FROM title t JOIN cast_info ci ON t.id = ci.movie_id " +
                "WHERE t.production_year >= 2000 AND ci.role_id = 1");

        assertEquals(1, result.joinEdges.size());
        assertTrue(result.joinEdges.get(0).leftAlias.equals("t")
                || result.joinEdges.get(0).rightAlias.equals("t"));
    }

    @Test
    void extractsTablesAndJoinEdgesFromAllBundledJobQueries() throws Exception {
        Path corpus = Path.of("..", "ai_engine", "benchmarks", "job", "queries");
        if (!Files.isDirectory(corpus)) {
            corpus = Path.of("ai_engine", "benchmarks", "job", "queries");
        }
        assertTrue(Files.isDirectory(corpus), "JOB query corpus should be present in the repository");

        try (Stream<Path> paths = Files.list(corpus)) {
            List<Path> sqlFiles = paths.filter(path -> path.toString().endsWith(".sql")).sorted().toList();
            assertEquals(113, sqlFiles.size());
            for (Path path : sqlFiles) {
                QueryFeatureExtractor.ExtractionResult result = extractor.extract(Files.readString(path));
                assertTrue(result.tableRefs.size() >= 2, path.getFileName() + " should contain multiple tables");
                assertTrue(!result.joinEdges.isEmpty(), path.getFileName() + " should expose join predicates");
            }
        }
    }
}
