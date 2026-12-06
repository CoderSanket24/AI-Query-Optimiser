"""Replay the IMDb workload against the Java admission and hint policies (JDK 25)."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from workload import get_templates


ROOT = Path(__file__).resolve().parents[2]
JAVA = ROOT / "middleware/src/main/java/com/aioptimizer/middleware/security"
RESOURCES = ROOT / "middleware/src/main/resources"


def cases():
    for template in get_templates(extra_unseen=True):
        for values in template["params"]:
            params = values if isinstance(values, tuple) else (values,)
            sql = template["sql"] % params
            aliases = ",".join(template["tables"])
            yield "\t".join((sql, aliases))


# This harness calls the same two classes that guard the HTTP execution route.
# Each mutation is a benign read outside the registered workload.
REPLAY = """
package com.aioptimizer.middleware.security;
import java.io.*;
import java.util.*;

public class Replay {
    public static void main(String[] args) throws IOException {
        int approved = 0, denied = 0, bound = 0, invalid = 0;
        var input = new BufferedReader(new InputStreamReader(System.in));
        for (String line; (line = input.readLine()) != null;) {
            String[] fields = line.split("\\t");
            String sql = fields[0];
            List<String> aliases = List.of(fields[1].split(","));
            String canonical = ReviewedQueryPolicy.prepare(sql);
            if (!canonical.equals(sql)) throw new AssertionError("Changed approved query");
            approved++;
            for (String control : List.of(sql.replace("MIN(", "MAX("),
                    sql.replace("SELECT ", "SELECT DISTINCT "),
                    sql.replaceFirst(" JOIN ", " LEFT JOIN "), sql + " LIMIT 1")) {
                try {
                    ReviewedQueryPolicy.prepare(control);
                    throw new AssertionError("Admitted unenrolled query");
                } catch (SecurityException expected) { denied++; }
            }
            String tree = aliases.getFirst();
            for (String alias : aliases.subList(1, aliases.size())) tree = "(" + tree + " " + alias + ")";
            if (!JoinHintPolicy.build(canonical, aliases, aliases, true)
                    .equals("/*+ Leading(" + tree + ") */ " + sql)) throw new AssertionError("Hint mismatch");
            bound++;
            List<String> duplicate = new ArrayList<>(aliases);
            duplicate.set(1, aliases.getFirst());
            List<String> foreign = new ArrayList<>(aliases);
            foreign.set(0, "other_table");
            for (List<String> control : List.of(duplicate, foreign, aliases.subList(1, aliases.size()))) {
                try {
                    JoinHintPolicy.build(canonical, aliases, control, true);
                    throw new AssertionError("Accepted invalid order");
                } catch (SecurityException expected) { invalid++; }
            }
        }
        System.out.printf("Approved=%d  Denied=%d  Valid hints=%d  Rejected orders=%d%n",
                          approved, denied, bound, invalid);
    }
}
"""


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp)
        replay = output / "Replay.java"
        replay.write_text(REPLAY, encoding="utf-8")
        subprocess.run(["javac", "-d", tmp, JAVA / "ReviewedQueryPolicy.java",
                        JAVA / "JoinHintPolicy.java", replay], check=True)
        shutil.copy(RESOURCES / "reviewed-queries.sql", output)
        subprocess.run(["java", "-cp", tmp, "com.aioptimizer.middleware.security.Replay"],
                       input="\n".join(cases()) + "\n", text=True, check=True)
