import math
from pydantic import BaseModel, model_validator
from typing import List, Optional


class FeedbackPayload(BaseModel):
    execution_id: Optional[str] = None
    tables:             List[str]
    real_names:         Optional[List[str]] = None  # physical names for schema stats
    chosen_order:       List[str]

    # Timing (split by QueryTelemetryService.java using System.nanoTime())
    latency_ms:         float           # total = wait + exec (kept for compatibility)
    exec_time_ms:       float = -1.0    # Raw JDBC time including reads, -1 for failed runs
    preview_only:       bool = False    # A capped result cannot provide a full-query reward
    wait_time_ms:       float = 0.0     # HikariCP pool wait       → Isolation Forest signal

    active_connections: int

    # Analytics linkage — query_id only; log_prob_old is read from server-side
    # pending store (experience_buffer) and must NOT be accepted from the client.
    query_id:           Optional[int]   = None
    hint_vetoed:        bool            = False
    cost_ratio:         Optional[float] = None
    # log_prob_old intentionally removed from the schema to prevent client tampering.

    @model_validator(mode="after")
    def valid_measurements(self):
        values = (self.latency_ms, self.exec_time_ms, self.wait_time_ms)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Timing values must be finite")
        if self.latency_ms < 0 or self.wait_time_ms < 0 or self.active_connections < 0:
            raise ValueError("Negative telemetry")
        if self.exec_time_ms < 0 and self.exec_time_ms != -1:
            raise ValueError("Invalid execution time")
        if self.cost_ratio is not None and (not math.isfinite(self.cost_ratio) or self.cost_ratio < 0):
            raise ValueError("Invalid cost ratio")
        return self
