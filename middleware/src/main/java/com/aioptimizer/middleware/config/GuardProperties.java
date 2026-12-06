package com.aioptimizer.middleware.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

@Component
@ConfigurationProperties(prefix = "optimizer.guard")
public class GuardProperties {

    private boolean enabled = true;
    private double costRatio = 1.2;

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public double getCostRatio() { return costRatio; }
    public void setCostRatio(double costRatio) { this.costRatio = costRatio; }
}
