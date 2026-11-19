from pydantic import BaseModel
from pydantic import model_validator
from typing import List, Optional
import math


class QueryState(BaseModel):
    tables:          List[str]            # aliases — identifiers used in pg_hint_plan hints
    real_names:      Optional[List[str]] = None  # physical table names for schema stats
                                                  # falls back to `tables` when absent
    join_conditions: List[str]            # join-graph edges: each entry is "leftAlias,rightAlias"
                                          # extracted from ON clauses by Java AST walker.
                                          # Empty list = single-table query or no parsed edges.
    original_sql:    str
    filtered_rows:  Optional[dict[str, float]] = None

    # Security flag set by Java after alias whitelist check.
    # False means at least one alias contains characters that could escape a
    # /* ... */ comment (e.g. */ or ;).  When False, Python must NOT emit a hint.
    aliases_safe:    bool = True

    @model_validator(mode="before")
    @classmethod
    def drop_invalid_filtered_rows(cls, values):
        if not isinstance(values, dict) or "filtered_rows" not in values:
            return values
        raw = values.get("filtered_rows")
        if not isinstance(raw, dict):
            values["filtered_rows"] = None
            return values
        aliases = set(values.get("tables") or [])
        valid = {}
        for alias, value in raw.items():
            if alias not in aliases or isinstance(value, bool):
                continue
            try:
                numeric = float(value)
            except (TypeError, ValueError, OverflowError):
                continue
            if math.isfinite(numeric) and numeric > 0:
                valid[alias] = numeric
        values["filtered_rows"] = valid or None
        return values
