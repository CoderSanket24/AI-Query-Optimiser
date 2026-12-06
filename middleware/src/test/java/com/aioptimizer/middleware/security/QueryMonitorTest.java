package com.aioptimizer.middleware.security;

import com.aioptimizer.middleware.controller.QueryController;
import com.aioptimizer.middleware.controller.QueryMonitorController;
import java.nio.file.Path;
import java.time.*;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.test.util.ReflectionTestUtils;
import org.springframework.web.server.ResponseStatusException;
import static org.junit.jupiter.api.Assertions.*;

class QueryMonitorTest {
    @TempDir Path directory;
    private final Clock clock = Clock.fixed(Instant.parse("2026-12-06T12:00:00Z"), ZoneOffset.UTC);
    private String sql(int year) {
        return "SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id WHERE t.production_year=" + year;
    }
    private QueryMonitor monitor(String mode) {
        return new QueryMonitor(directory.resolve("state.json"), mode, 2, 1, clock);
    }
    private String trigger(QueryMonitor m) {
        m.inspect(sql(2025)); m.inspect(sql(2025));
        m.inspect(sql(1980));
        return m.inspect(sql(1981)).profileId();
    }
    @Test void observeNeverBlocksAndEnforceTargetsOnlyUnusualRanges() {
        var m = monitor("observe");
        trigger(m);
        assertTrue(m.inspect(sql(1982)).allowed());
        var enforced = monitor("enforce");
        enforced.inspect(sql(1983));
        assertFalse(enforced.inspect(sql(1984)).allowed());
        assertTrue(enforced.inspect(sql(2025)).allowed());
    }
    @Test void approvalLiftsThrottleWithinScopeAndSurvivesRestart() {
        var m = monitor("enforce");
        String id = trigger(m);
        assertFalse(m.inspect(sql(1982)).allowed());
        m.approve(id, new QueryMonitor.Approval(1980, 2000, clock.millis() + 3600000, 0, 0, 24));
        assertEquals("approved", monitor("enforce").inspect(sql(1990)).state());
        assertFalse(m.inspect(sql(1970)).allowed());
    }
    @Test void scheduledApprovalAndExpiry() {
        var m = monitor("enforce");
        String id = trigger(m);
        m.approve(id, new QueryMonitor.Approval(1980, 2000, clock.millis() + 86400000, 6, 12, 1));
        assertEquals("approved", m.inspect(sql(1990)).state());
        var later = new QueryMonitor(directory.resolve("state.json"), "enforce", 2, 1,
            Clock.offset(clock, Duration.ofHours(2)));
        assertNotEquals("approved", later.inspect(sql(1990)).state());
    }
    @Test void cooldownAndSpacingAllowRecovery() {
        var m = monitor("enforce");
        trigger(m);
        assertFalse(m.inspect(sql(1982)).allowed());
        var later = new QueryMonitor(directory.resolve("state.json"), "enforce", 2, 1,
            Clock.offset(clock, Duration.ofSeconds(11)));
        assertTrue(later.inspect(sql(1982)).allowed());
        var cooled = new QueryMonitor(directory.resolve("state.json"), "enforce", 2, 1,
            Clock.offset(clock, Duration.ofMinutes(11)));
        assertEquals("normal", cooled.inspect(sql(1983)).state());
    }
    @Test void throttlingHappensBeforeDatabaseOrOptimizerCalls() {
        var m = monitor("enforce");
        trigger(m);
        var controller = new QueryController(null, new AstFirewall(), null, null, null, null);
        ReflectionTestUtils.setField(controller, "queryMonitor", m);
        var response = controller.executeQuery(Map.of("query", sql(1982)));
        assertEquals(429, response.getStatusCode().value());
        assertEquals("10", response.getHeaders().getFirst("Retry-After"));
    }
    @Test void administratorAuthenticationAndApprovalValidation() {
        var m = monitor("observe");
        String id = trigger(m);
        var controller = new QueryMonitorController(m, "a".repeat(32));
        assertThrows(ResponseStatusException.class, () -> controller.status(null));
        assertThrows(ResponseStatusException.class, () -> controller.status("Bearer bad"));
        assertEquals("observe", controller.status("Bearer " + "a".repeat(32)).get("mode"));
        assertThrows(IllegalArgumentException.class, () -> m.approve(id,
            new QueryMonitor.Approval(2000, 1980, clock.millis() + 1000, 0, 0, 24)));
    }
    @Test void rangeCoverageAndDistinctNonRangePredicates() {
        var range = QueryRange.parse(sql(2000).replace("=2000", " BETWEEN 1980 AND 1990"));
        assertEquals(1980, range.low());
        assertEquals(1990, range.high());
        var ids = QueryRange.parse("SELECT MIN(n.name) FROM cast_info ci JOIN name n ON ci.person_id=n.id WHERE ci.id >= 10 AND ci.id < 20");
        assertEquals(19, ids.high());
        assertNull(QueryRange.parse("SELECT t.title FROM title t WHERE t.kind_id=1"));
    }
}
