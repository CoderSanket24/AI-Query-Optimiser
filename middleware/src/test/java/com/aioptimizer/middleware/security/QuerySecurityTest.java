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
    @ValueSource(strings = {"accepted", "no_hint", "unprofiled"})
    void routeExecutesOnlyLocallyConstructedSql(String outcome) throws Exception {
        boolean hinted = outcome.equals("accepted");
        boolean proposed = !outcome.equals("no_hint");
        String proposal = proposed ? "/*+ Leading((ci t)) */ " + approved : approved;
        String expected = hinted ? proposal : approved;
        var executions = new java.util.ArrayList<String>();
        var executor = new QueryTelemetryService() {
            @Override public TelemetryResult executeAndTrack(String sql) {
                executions.add(sql);
                return new TelemetryResult(4, 3, 1, 1, 0, 0);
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
                .andRespond(withSuccess("{}", MediaType.APPLICATION_JSON));
        var response = controller.executeQuery(Map.of("query", approved));
        assertEquals(200, response.getStatusCode().value());
        assertEquals(expected, ((Map<?, ?>) response.getBody()).get("executed_sql"));
        assertEquals(hinted ? List.of("ci","t") : List.of(), ((Map<?, ?>) response.getBody()).get("executed_order"));
        assertEquals(expected, ((Map<?, ?>) response.getBody()).get("optimized_query"));
        assertEquals(proposal, ((Map<?, ?>) response.getBody()).get("proposed_sql"));
        assertEquals(hinted ? "leading" : "postgres", ((Map<?, ?>) response.getBody()).get("plan_method"));
        assertEquals(List.of(expected), executions);
        org.mockito.Mockito.verify(audit).append(org.mockito.ArgumentMatchers.eq("execution_completed"), org.mockito.ArgumentMatchers.anyMap());
        server.verify();
    }
}
