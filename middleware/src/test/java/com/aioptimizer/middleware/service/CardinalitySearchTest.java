package com.aioptimizer.middleware.service;

import com.aioptimizer.middleware.security.JoinHintPolicy;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import javax.sql.DataSource;
import java.util.*;
import static com.aioptimizer.middleware.service.CardinalitySearch.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class CardinalitySearchTest {
    private static final String SQL = "SELECT min(a.id) FROM movie a, movie b, movie c WHERE a.id=b.id AND a.id=c.id";
    private static final List<String> ORDER = List.of("b","a","c");
    private static final String SEED = PlanProfile.key(SQL, JoinHintPolicy.measured(SQL, ORDER, ORDER));
    private static final String TREE = """
        {"Node Type":"Gather","Workers Launched":2,"Plans":[
          {"Node Type":"Nested Loop","Join Type":"Inner","Plan Rows":10,"Actual Rows":5000,"Actual Loops":3,"Plans":[
            {"Node Type":"Hash Join","Join Type":"Inner","Plan Rows":10,"Actual Rows":20000,"Actual Loops":3,"Plans":[
              {"Relation Name":"movie","Alias":"a","Plan Rows":30},
              {"Relation Name":"movie","Alias":"b","Plan Rows":30}]},
            {"Relation Name":"movie","Alias":"c","Plan Rows":1,"Actual Loops":60000}]}]}
        """;
    @TempDir Path dir;

    @Test void restoresTheMeasuredAliasMaskAfterAChangeOfPolicy() throws Exception {
        // The measurement used [b,a,c]. The deployed policy now proposes [c,b,a].
        var live = List.of("c","b","a");
        String expected = "/*+ Rows(b a #120) */ " + SQL;
        String key = PlanProfile.key(SQL, expected);
        String data = """
            {"basis":[1,2,0],"avoidLoops":false,"fixes":[{"mask":3,"rows":120}]}""";
        var path = dir.resolve(key+".rows");
        Files.writeString(path, data);
        assertEquals(expected, restore(dir,key,SQL,live));
        assertThrows(IllegalArgumentException.class, () -> restore(dir,key,SQL,ORDER));
        for (String invalid : List.of("1,2,2", "1,2", "1,2,3", "1,2,-1", "1,null,0")) {
            Files.writeString(path, data.replace("1,2,0",invalid));
            assertThrows(IllegalArgumentException.class, () -> restore(dir,key,SQL,live));
        }
    }

    @Test void usesParallelTotalsOnlyForIntermediatesAndBoundsCandidates() {
        var result = analyze(PlanProfile.JSON.readTree(TREE), ORDER);
        assertEquals(List.of(new Fix(3,60000)), result.fixes());
        assertEquals(2000.0, result.maxError());
        assertEquals(60000, result.probes());
        assertEquals(3, result.candidates().size());
        assertEquals("/*+ Rows(b a #60000) */ "+SQL, result.candidates().getFirst().hint(SQL, ORDER));
    }

    @Test void suppressesSmallErrorsUnexecutedAndRepeatedSubplans() {
        for (var tree : List.of(TREE.replace("20000","39"), TREE.replace("20000","0").replace("Loops\":3","Loops\":0"),
                TREE.replace("Loops\":3","Loops\":100"),TREE.replace("Inner","Left"))) {
            assertTrue(analyze(PlanProfile.JSON.readTree(tree),ORDER).fixes().isEmpty());
        }
    }

    @Test void rejectsInvalidHintsAndTampering() throws Exception {
        for (var fix : List.of(new Fix(0,1),new Fix(7,1),new Fix(9,1),new Fix(1,1),new Fix(3,0),new Fix(3,-1))) {
            assertThrows(IllegalArgumentException.class, () -> new Spec(false,List.of(fix)).hint(SQL,ORDER));
        }
        var spec = new Spec(false,List.of(new Fix(3,2)));
        assertThrows(IllegalArgumentException.class, () -> spec.hint(SQL,List.of("a","b)*/","c")));
        String key=PlanProfile.key(SQL,spec.hint(SQL,ORDER));
        spec.save(dir, key);
        assertEquals(spec.hint(SQL,ORDER),restore(dir,key,SQL,ORDER));
        assertThrows(IllegalArgumentException.class, () -> restore(dir,"../x",SQL,ORDER));
        assertThrows(IllegalArgumentException.class, () -> restore(dir,key,SQL+" AND a.id>1",ORDER));
        Files.writeString(dir.resolve(key+".rows"),"{}".repeat(3000));
        assertThrows(IllegalArgumentException.class, () -> restore(dir,key,SQL,ORDER));
    }

    @Test void requiresFourFreshPairsAndKeepsExistingChoiceOnRerun() throws Exception {
        List<String> calls = new ArrayList<>();
        PlanProfile.Probe db = sql -> {
            if (sql.startsWith("EXPLAIN (ANALYZE")) {
                calls.add(sql);
                int time = sql.contains("Rows(") ? 50 : 100;
                return "[{\"Execution Time\":"+time+",\"Plan\":"+TREE+"}]";
            }
            if (sql.startsWith("EXPLAIN")) {
                int cost=sql.contains("Rows(") ? 140 : 100;
                return "[{\"Plan\":{\"Total Cost\":"+cost+",\"Plans\":["+TREE+"]}}]";
            }
            return "stats";
        };
        var p=new PlanProfiler.Proposal(SQL,ORDER);
        PlanProfiler.run(db, n -> db,dir,p,List.of("--cardinality"));
        String choice=Files.readString(dir.resolve(SEED+".choice")).strip();
        assertTrue(choice.startsWith("rows:"));
        assertEquals(4,PlanProfile.read(dir,choice.substring(5)).pairs().size());
        int count=calls.size();
        assertTrue(count>=10);
        PlanProfiler.run(db, n -> db,dir,p,List.of("--check"));
        PlanProfiler.run(db, n -> db,dir,p,List.of("--cardinality"));
        assertEquals(count,calls.size());
        assertEquals(choice,Files.readString(dir.resolve(SEED+".choice")).strip());
    }

    @Test void slowCandidatesLeaveOnlyAFallbackMarker() throws Exception {
        PlanProfile.Probe db = sql -> "[{\"Execution Time\":100,\"Plan\":"+TREE+"}]";
        PlanProfiler.run(db,n->db,dir,new PlanProfiler.Proposal(SQL,ORDER),List.of("--cardinality"));
        assertEquals("postgres",Files.readString(dir.resolve(SEED+".choice")));
    }

    @Test void timeoutFallsBackButOtherDatabaseFailuresPropagate() throws Exception {
        var proposal = new PlanProfiler.Proposal(SQL, ORDER);
        PlanProfile.Probe timeout = sql -> { throw new java.sql.SQLException("statement timeout", "57014"); };
        PlanProfiler.run(timeout, n -> timeout, dir, proposal, List.of("--cardinality"));
        assertEquals("postgres", Files.readString(dir.resolve(SEED + ".choice")));
        PlanProfile.Probe failure = sql -> { throw new java.sql.SQLException("connection lost", "08006"); };
        assertThrows(java.sql.SQLException.class,
                () -> PlanProfiler.run(failure, n -> failure, dir, proposal, List.of("--cardinality")));
    }

    @Test void liveSelectionReadsVerifiedScanOrderAndRejectsCorruptedEvidence() throws Exception {
        var graph = new QueryFeatureExtractor().extract(SQL);
        var props = new com.aioptimizer.middleware.config.GuardProperties();
        props.setProfileDirectory(dir.toString());
        var source = mock(DataSource.class);
        var conn = mock(Connection.class);
        var stmt = mock(Statement.class);
        when(source.getConnection()).thenReturn(conn);
        when(conn.createStatement()).thenReturn(stmt);
        PlanProfile.Probe planner = sql -> {
            if (!sql.startsWith("EXPLAIN")) return "db";
            int cost = sql.contains("Rows(") ? 99 : 100;
            return "[{\"Plan\":{\"Total Cost\":"+cost+",\"Plans\":["+TREE+"]}}]";
        };
        when(stmt.executeQuery(anyString())).thenAnswer(call -> {
            String sql = call.getArgument(0);
            assertFalse(sql.contains("ANALYZE"));
            var result = mock(ResultSet.class);
            when(result.next()).thenReturn(true);
            String plan = planner.query(sql);
            when(result.getString(1)).thenReturn(plan);
            return result;
        });
        var spec = new Spec(false, List.of(new Fix(3, 60_000)));
        String hint = spec.hint(SQL, ORDER);
        String key = PlanProfile.key(SQL, hint);
        spec.save(dir, key);
        Files.writeString(dir.resolve(SEED + ".choice"), PREFIX + key);
        var guard = new PlanCostGuard(source, props);
        assertFalse(guard.select(SQL, graph, ORDER, true).applied());
        verifyNoInteractions(source);
        var base = new PlanProfile.Timing(100.0, false);
        var fast = new PlanProfile.Timing(50.0, false);
        var a = new PlanProfile.Pair(false, base, fast);
        var b = new PlanProfile.Pair(true, base, fast);
        new PlanProfile(key, "measured", PlanProfile.inspect(planner, SQL, hint),
                QueryTelemetryService.STATEMENT_TIMEOUT_MS, List.of(a,b,a,b), null).save(dir);
        var selected = guard.select(SQL, graph, ORDER, true);
        assertTrue(selected.applied());
        assertTrue(selected.skipPolicyFeedback());
        assertEquals(List.of("a","b","c"), selected.order());
        assertEquals(hint, selected.sql());
        assertFalse(guard.select(SQL, graph, ORDER, false).applied());
        new Spec(false, List.of(new Fix(3, 2))).save(dir, key);
        var rejected = guard.select(SQL, graph, ORDER, true);
        assertFalse(rejected.applied());
        assertEquals(SQL, rejected.sql());
        verify(source, times(1)).getConnection();
    }
}
