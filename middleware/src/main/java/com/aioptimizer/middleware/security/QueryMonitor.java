package com.aioptimizer.middleware.security;

import java.nio.file.*;
import java.time.*;
import java.util.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;

@Service
public class QueryMonitor {
    private final Path file;
    private final String mode;
    private final int warmup;
    private final double threshold;
    private final Clock clock;
    private final JsonMapper json = JsonMapper.builder().build();
    private final Map<String, Profile> profiles;
    private static final long WINDOW_MS = 300_000;
    private static final long COOLDOWN_MS = 600_000;
    private static final long SPACING_MS = 10_000;

    public static class Profile {
        public String id;
        public String family;
        public int samples;
        public long low = Long.MAX_VALUE;
        public long high = Long.MIN_VALUE;
        public double meanWidth;
        public double score;
        public boolean alert;
        public long alertLow = Long.MAX_VALUE;
        public long alertHigh = Long.MIN_VALUE;
        public long lastUnusual;
        public long nextAllowed;
        public long observedLow = Long.MAX_VALUE;
        public long observedHigh = Long.MIN_VALUE;
        public List<Seen> recent = new ArrayList<>();
        public List<Approval> approvals = new ArrayList<>();
    }
    public record Seen(long low, long high, long time) { }
    public record Decision(boolean allowed, String state, String profileId, long retryAfterSeconds) { }
    public record Approval(long low, long high, long expiresAt, int dayOfMonth, int hourUtc, int durationHours) {
        boolean permits(QueryRange range, long now) {
            if (range.low() < low || range.high() > high || now >= expiresAt) return false;
            if (dayOfMonth == 0) return true;
            var date = Instant.ofEpochMilli(now).atZone(ZoneOffset.UTC);
            return date.getDayOfMonth() == dayOfMonth && date.getHour() >= hourUtc
                && date.getHour() < hourUtc + durationHours;
        }
    }

    @Autowired
    public QueryMonitor(@Value("${JOINSENSE_MONITOR_STATE:security-state/query-monitor.json}") String path,
            @Value("${JOINSENSE_MONITOR_MODE:observe}") String mode,
            @Value("${JOINSENSE_MONITOR_WARMUP:30}") int warmup,
            @Value("${JOINSENSE_MONITOR_THRESHOLD:3}") double threshold) {
        this(Path.of(path), mode, warmup, threshold, Clock.systemUTC());
    }

    QueryMonitor(Path file, String mode, int warmup, double threshold, Clock clock) {
        if (!Set.of("observe", "enforce").contains(mode) || warmup < 2 || !Double.isFinite(threshold) || threshold <= 0)
            throw new IllegalArgumentException("Invalid query monitor configuration");
        this.file = file.toAbsolutePath();
        this.mode = mode;
        this.warmup = warmup;
        this.threshold = threshold;
        this.clock = clock;
        try {
            profiles = Files.exists(file) ? json.readValue(Files.readString(file),
                new TypeReference<LinkedHashMap<String, Profile>>() {}) : new LinkedHashMap<>();
        } catch (Exception error) {
            throw new IllegalStateException("Cannot restore query monitoring state", error);
        }
    }

    public synchronized Decision inspect(String admittedSql) {
        QueryRange range = QueryRange.parse(admittedSql);
        if (range == null || range.high() < range.low()) return new Decision(true, "untracked", null, 0);
        Profile p = profiles.get(range.family());
        if (p == null) {
            if (profiles.size() >= 512) return new Decision(true, "profile_capacity", null, 0);
            p = new Profile();
            p.id = UUID.randomUUID().toString();
            p.family = range.family();
            profiles.put(range.family(), p);
        }
        long now = clock.millis();
        p.approvals.removeIf(a -> now >= a.expiresAt());
        for (Approval a : p.approvals) {
            if (a.permits(range, now)) return new Decision(true, "approved", p.id, 0);
        }
        if (p.samples < warmup) {
            p.samples++;
            p.low = Math.min(p.low, range.low());
            p.high = Math.max(p.high, range.high());
            p.meanWidth += ((double) range.high() - range.low() + 1 - p.meanWidth) / p.samples;
            persist();
            return new Decision(true, "learning", p.id, 0);
        }
        if (now - p.lastUnusual >= COOLDOWN_MS) {
            p.alert = false;
            p.score = 0;
            p.alertLow = Long.MAX_VALUE;
            p.alertHigh = Long.MIN_VALUE;
        }
        p.recent.removeIf(r -> now - r.time() >= WINDOW_MS);
        boolean unusual = range.low() < p.low || range.high() > p.high;
        double novel = novelCoverage(range, p);
        if (!p.alert) p.score = Math.max(0, p.score + Math.min(4, novel / p.meanWidth) - 0.5);
        if (unusual) {
            p.lastUnusual = now;
            p.observedLow = Math.min(p.observedLow, range.low());
            p.observedHigh = Math.max(p.observedHigh, range.high());
        }
        if (!p.alert && p.score >= threshold) {
            p.alert = true;
            p.alertLow = range.low();
            p.alertHigh = range.high();
        }
        boolean throttled = mode.equals("enforce") && p.alert && unusual;
        long retry = throttled ? Math.max(0, (p.nextAllowed - now + 999) / 1000) : 0;
        if (retry == 0) {
            p.recent.add(new Seen(range.low(), range.high(), now));
            if (p.recent.size() > 512) p.recent.removeFirst();
            if (throttled) p.nextAllowed = now + SPACING_MS;
        }
        persist();
        return new Decision(retry == 0, throttled ? "throttled" : p.alert ? "alert" : "normal", p.id, retry);
    }

    private static double novelCoverage(QueryRange query, Profile p) {
        var intervals = new ArrayList<>(p.recent);
        intervals.add(new Seen(p.low, p.high, 0));
        intervals.sort(Comparator.comparingLong(Seen::low));
        long cursor = query.low();
        double unseen = 0;
        for (Seen interval : intervals) {
            if (interval.high() < cursor || interval.low() > query.high()) continue;
            unseen += Math.max(0, interval.low() - cursor);
            cursor = Math.max(cursor, Math.min(query.high(), interval.high()) + 1);
        }
        return unseen + Math.max(0, query.high() - cursor + 1);
    }

    public synchronized Map<String, Object> status() {
        // Serialize a snapshot so HTTP serialization cannot race with request updates.
        return Map.of("mode", mode, "warmup", warmup, "threshold", threshold,
            "profiles", json.readTree(json.writeValueAsString(profiles.values())));
    }

    public synchronized void approve(String id, Approval approval) {
        long now = clock.millis();
        if (approval.low < 0 || approval.high < approval.low || approval.high > Integer.MAX_VALUE
                || approval.expiresAt <= now || approval.expiresAt > now + 366L * 86400000
                || approval.dayOfMonth < 0 || approval.dayOfMonth > 31
                || approval.hourUtc < 0 || approval.hourUtc > 23
                || approval.durationHours < 1 || approval.hourUtc + approval.durationHours > 24)
            throw new IllegalArgumentException("Invalid approval scope or schedule");
        Profile p = profiles.values().stream().filter(v -> v.id.equals(id)).findFirst()
            .orElseThrow(() -> new IllegalArgumentException("Unknown profile"));
        p.approvals.removeIf(a -> a.expiresAt() <= now);
        if (p.approvals.size() >= 64) throw new IllegalArgumentException("Approval capacity reached");
        p.approvals.add(approval);
        try {
            persist();
        } catch (RuntimeException error) {
            p.approvals.removeLast();
            throw error;
        }
    }

    private void persist() {
        try {
            Files.createDirectories(file.getParent());
            Path temporary = Files.createTempFile(file.getParent(), "monitor-", ".tmp");
            try {
                Files.writeString(temporary, json.writeValueAsString(profiles));
                Files.move(temporary, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } finally {
                Files.deleteIfExists(temporary);
            }
        } catch (Exception error) {
            throw new IllegalStateException("Cannot persist query monitoring state", error);
        }
    }
}
