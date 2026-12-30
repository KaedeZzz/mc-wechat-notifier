package com.kaedezzz.mcwechatnotifier;

import java.time.ZoneId;
import java.util.List;

/**
 * Immutable snapshot of runtime configuration values.
 */
public record NotifierSettings(
        String serverName,
        String timezone,
        boolean notifyJoin,
        boolean notifyLeave,
        boolean notifyServerStart,
        boolean notifyServerStop,
        int joinCooldownSeconds,
        List<String> ignorePlayers,
        boolean wecomEnabled,
        String wecomWebhookUrl,
        String wecomMsgType,
        boolean wecomMentionAll,
        List<String> wecomMentionedMobiles,
        boolean pushplusEnabled,
        String pushplusToken,
        String pushplusTopic,
        String pushplusTemplate,
        boolean customWebhookEnabled,
        String customWebhookUrl,
        int timeoutSeconds,
        int maxRetryAttempts,
        int retryBackoffSeconds
) {
    public ZoneId resolveZoneId() {
        try {
            return ZoneId.of(timezone);
        } catch (Exception ignored) {
            return ZoneId.systemDefault();
        }
    }

    public boolean isWeComConfigured() {
        return wecomEnabled
                && wecomWebhookUrl != null
                && !wecomWebhookUrl.isBlank()
                && !wecomWebhookUrl.contains("YOUR_KEY_HERE");
    }

    public boolean isPushPlusConfigured() {
        return pushplusEnabled
                && pushplusToken != null
                && !pushplusToken.isBlank()
                && !pushplusToken.equals("YOUR_PUSHPLUS_TOKEN");
    }

    public boolean isCustomWebhookConfigured() {
        return customWebhookEnabled
                && customWebhookUrl != null
                && !customWebhookUrl.isBlank();
    }

    public boolean hasAnyConfiguredChannel() {
        return isWeComConfigured() || isPushPlusConfigured() || isCustomWebhookConfigured();
    }
}
