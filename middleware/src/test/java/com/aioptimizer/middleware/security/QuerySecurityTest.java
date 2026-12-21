package com.aioptimizer.middleware.security;

import com.aioptimizer.middleware.controller.QueryController;
import com.aioptimizer.middleware.service.QueryFeatureExtractor;
import com.aioptimizer.middleware.service.QueryTelemetryService;
import com.aioptimizer.middleware.service.FilterEstimator;
import com.aioptimizer.middleware.service.PlanCostGuard;
import com.aioptimizer.middleware.service.CarbonEstimator;
import com.aioptimizer.middleware.config.CarbonProperties;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.http.MediaType;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.test.web.client.MockRestServiceServer;
import org.springframework.web.client.RestTemplate;

import static org.junit.jupiter.api.Assertions.*;
import static org.springframework.test.web.client.match.MockRestRequestMatchers.requestTo;
import static org.springframework.test.web.client.response.MockRestResponseCreators.withSuccess;

class QuerySecurityTest {
    @org.junit.jupiter.api.io.TempDir java.nio.file.Path keyDirectory;
    private final AstFirewall firewall = new AstFirewall();
    private final String approved = "SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=1985";

    @Test void reconstructsOnlyReviewedSql() {
        assertEquals(approved, firewall.prepareQuery(approved.toLowerCase().replace("=1985", " = 01985") + ";\n"));
        assertThrows(SecurityException.class, () -> firewall.prepareQuery(approved.replace("1985", "2147483648")));
        assertThrows(SecurityException.class, () -> firewall.prepareQuery(approved.replace("1985", "?")));
        assertThrows(SecurityException.class, () -> firewall.prepareQuery(approved.replace("MIN", "MAX")));
        assertThrows(SecurityException.class, () -> firewall.prepareQuery(" ".repeat(8193) + approved));
    }

    @Test void enforcesTheReviewedLimit() {
        String demo = "SELECT t.title FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=1980 LIMIT 10";
        assertEquals(demo, firewall.prepareQuery(demo));
        assertThrows(SecurityException.class, () -> firewall.prepareQuery(demo.replace("LIMIT 10", "LIMIT 20")));
    }

    @Test void hintIsAlwaysBoundToLocalSqlAndItsAliases() {
        var aliases = List.of("t", "ci", "n");
        assertEquals("/*+ Leading(((ci t) n)) */ " + approved,
            JoinHintPolicy.build(approved, aliases, List.of("ci", "t", "n"), true));
        assertEquals(approved, JoinHintPolicy.build(approved, aliases, null, false));
        for (List<?> order : List.of(List.of("t", "ci"), List.of("t", "ci", "ci"),
                List.of("t", "ci", "k"), List.of("t", "ci", 1))) {
            assertThrows(SecurityException.class, () -> JoinHintPolicy.build(approved, aliases, order, true));
        }
    }

    @Test void routeDeniesAnUnreviewedReadBeforeAnyServiceIsNeeded() {
        var controller = new QueryController(null, firewall, new QueryFeatureExtractor(), null, null, null);
        var response = controller.executeQuery(Map.of("query", approved.replace("MIN", "MAX")));
        assertEquals(403, response.getStatusCode().value());
    }

    @Test void baselineUsesTheSameAdmissionAndNeverAsksForAPolicy() {
        var executed = new java.util.ArrayList<String>();
        var service = new QueryTelemetryService() {
            @Override public TelemetryResult executeAndTrack(String sql) {
                executed.add(sql);
                return new TelemetryResult(8, 7, 1, 1, 0, 0);
            }
        };
        var controller = new QueryController(service, firewall, null, new CarbonEstimator(new CarbonProperties()), null, null);
        var audit = org.mockito.Mockito.mock(MerkleAudit.class);
        ReflectionTestUtils.setField(controller, "audit", audit);
        assertEquals(403, controller.executeQuery(Map.of("query", "SELECT 42", "mode", "postgres")).getStatusCode().value());
        assertEquals(400, controller.executeQuery(Map.of("query", approved, "mode", "unknown")).getStatusCode().value());
        var response = controller.executeQuery(Map.of("query", approved, "mode", "postgres"));
        assertEquals(200, response.getStatusCode().value());
        assertEquals(List.of(approved), executed);
        var body = (Map<?,?>) response.getBody();
        assertEquals("postgres", body.get("request_mode"));
        assertEquals(false, body.get("hint_applied"));
        assertEquals(approved, body.get("executed_sql"));
        org.mockito.Mockito.verify(audit).append(org.mockito.ArgumentMatchers.eq("execution_completed"), org.mockito.ArgumentMatchers.anyMap());
    }

    @Test void demoRejectsNonMovieSourcesAndCallerHintsBeforeExecution() {
        ReflectionTestUtils.setField(firewall, "reviewedTemplatesOnly", false);
        for (String sql : List.of("SELECT * FROM pg_catalog.pg_tables", "SELECT * FROM private_data",
                "SELECT t.id INTO other FROM title t", "SELECT t.id FROM title t FOR UPDATE",
                "SELECT t.id FROM title t; SELECT t.id FROM title t", "SELECT /*+ fake */ t.id FROM title t",
                "SELECT (SELECT count(*) FROM pg_tables) FROM title t", "SELECT random() FROM title t")) {
            assertThrows(SecurityException.class, () -> firewall.prepareQuery(sql), sql);
        }
        String sql = "SELECT DISTINCT t.title FROM title t WHERE t.title ILIKE '%Marvel%' ORDER BY t.title LIMIT 20";
        assertEquals(sql, firewall.prepareQuery(sql));
    }

    @Test void demoPreservesAllJobQueriesForMeasuredProfileMatching() throws Exception {
        ReflectionTestUtils.setField(firewall, "reviewedTemplatesOnly", false);
        try (var paths = java.nio.file.Files.list(java.nio.file.Path.of("../ai_engine/benchmarks/job/queries"))) {
            var queries = paths.filter(path -> path.toString().endsWith(".sql")).toList();
            assertEquals(113, queries.size());
            for (var path : queries) {
                String sql = java.nio.file.Files.readString(path).trim();
                assertEquals(sql, assertDoesNotThrow(() -> firewall.prepareQuery(sql), path.toString()));
            }
        }
    }

    @Test void measuredHintsMatchPostgresUnquotedAliasesWithoutChangingSql() {
        var sql = "SELECT AT.id FROM aka_title AT, title T WHERE AT.movie_id=T.id";
        assertEquals("/*+ Leading((at t)) */ " + sql,
                JoinHintPolicy.measured(sql, List.of("AT","T"), List.of("AT","T")));
        assertThrows(SecurityException.class, () -> JoinHintPolicy.measured(sql,
                List.of("AT","T"), List.of("AT","not_an_alias")));
    }

    @Test void limitsPlannerSettingToMeasuredJobSizedJoins() {
        var wide = java.util.stream.IntStream.range(0, 12).mapToObj(i -> "t" + i).toList();
        assertTrue(JoinHintPolicy.measured(approved, wide, wide).startsWith("/*+ Set(geqo off) Leading("));
        assertFalse(JoinHintPolicy.build(approved, wide, wide, true).contains("Set("));
        var beyondJob = java.util.stream.IntStream.range(0, 18).mapToObj(i -> "t" + i).toList();
        assertFalse(JoinHintPolicy.measured(approved, beyondJob, beyondJob).contains("Set("));
    }

    @ParameterizedTest
    @ValueSource(strings = {"accepted", "no_hint", "unprofiled", "preview"})
    void routeExecutesOnlyLocallyConstructedSql(String outcome) throws Exception {
        boolean preview = outcome.equals("preview");
        boolean hinted = outcome.equals("accepted") || preview;
        boolean proposed = !outcome.equals("no_hint");
        String proposal = proposed ? "/*+ Leading((ci t)) */ " + approved : approved;
        String expected = hinted ? proposal : approved;
        var executions = new java.util.ArrayList<String>();
        var executor = new QueryTelemetryService() {
            @Override public TelemetryResult executeAndTrack(String sql) {
                executions.add(sql);
                var result = new TelemetryResult(4, 3, 1, 1, 0, 0);
                result.resultSet = new ResultSetData(List.of(new Column("title", "text")),
                    List.of(List.of("local film result")), 100, preview);
                return result;
            }
        };
        var guard = new PlanCostGuard(null, new com.aioptimizer.middleware.config.GuardProperties()) {
            @Override public Decision evaluate(String original, String candidate) {
                assertTrue(proposed);
                assertEquals(approved, original);
                assertEquals(proposal, candidate);
                if (!hinted) return new Decision(true, null, "unprofiled");
                return new Decision(false, 1.0, "allowed");
            }
        };
        var filter = new FilterEstimator(null) {
            @Override public Map<String, Double> estimate(String sql, List<QueryFeatureExtractor.TableRef> refs) {
                return Map.of();
            }
        };
        var carbon = new CarbonEstimator(new CarbonProperties());
        var controller = new QueryController(executor, firewall, new QueryFeatureExtractor(),
                carbon, filter, guard);
        var audit = org.mockito.Mockito.mock(MerkleAudit.class);
        ReflectionTestUtils.setField(controller, "audit", audit);
        var pair = java.security.KeyPairGenerator.getInstance("Ed25519").generateKeyPair();
        var keyFile = keyDirectory.resolve("private.pem");
        java.nio.file.Files.writeString(keyFile, "-----BEGIN PRIVATE KEY-----\n"
            + java.util.Base64.getEncoder().encodeToString(pair.getPrivate().getEncoded())
            + "\n-----END PRIVATE KEY-----");
        var signer = new ExecutionReceiptSigner();
        ReflectionTestUtils.setField(signer, "keyPath", keyFile.toString());
        ReflectionTestUtils.setField(controller, "receiptSigner", signer);
        var http = (RestTemplate) ReflectionTestUtils.getField(controller, "restTemplate");
        var server = MockRestServiceServer.bindTo(http).build();
        String reply = """
                {"chosen_order":["ci","t"],"hint_applied":%s,"optimized_query":"SELECT 42"}
                """.formatted(proposed);
        server.expect(requestTo("http://localhost:8000/optimize"))
                .andRespond(withSuccess(reply, MediaType.APPLICATION_JSON));
        server.expect(requestTo("http://localhost:8000/feedback"))
                .andExpect(request -> {
                    String body = ((org.springframework.mock.http.client.MockClientHttpRequest) request).getBodyAsString();
                    assertTrue(body.contains("\"preview_only\":" + preview));
                    assertFalse(body.contains("local film result"));
                })
                .andRespond(withSuccess("{}", MediaType.APPLICATION_JSON));
        var response = controller.executeQuery(Map.of("query", approved));
        assertEquals(200, response.getStatusCode().value());
        assertEquals(expected, ((Map<?, ?>) response.getBody()).get("executed_sql"));
        assertEquals(hinted ? List.of("ci","t") : List.of(), ((Map<?, ?>) response.getBody()).get("executed_order"));
        assertEquals(expected, ((Map<?, ?>) response.getBody()).get("optimized_query"));
        assertEquals("optimized", ((Map<?, ?>) response.getBody()).get("request_mode"));
        assertTrue(((Map<?, ?>) response.getBody()).containsKey("result_set"));
        assertEquals(proposal, ((Map<?, ?>) response.getBody()).get("proposed_sql"));
        assertEquals(hinted ? "leading" : "postgres", ((Map<?, ?>) response.getBody()).get("plan_method"));
        assertEquals(List.of(expected), executions);
        org.mockito.Mockito.verify(audit).append(org.mockito.ArgumentMatchers.eq("execution_completed"), org.mockito.ArgumentMatchers.anyMap());
        server.verify();
    }
}
