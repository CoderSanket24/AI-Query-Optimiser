package com.aioptimizer.middleware.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

@Component
@ConfigurationProperties(prefix = "optimizer.guard")
public class GuardProperties {

    public enum Mode { COST, MEASURED }

    private boolean enabled = true;
    private double costRatio = 1.2;
    private Mode mode = Mode.MEASURED;
    private String profileDirectory = "plan-profiles";

    public Mode getMode() { return mode; }
    public void setMode(Mode mode) { this.mode = mode; }
    public String getProfileDirectory() { return profileDirectory; }
    public void setProfileDirectory(String profileDirectory) { this.profileDirectory = profileDirectory; }

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public double getCostRatio() { return costRatio; }
    public void setCostRatio(double costRatio) { this.costRatio = costRatio; }
}
