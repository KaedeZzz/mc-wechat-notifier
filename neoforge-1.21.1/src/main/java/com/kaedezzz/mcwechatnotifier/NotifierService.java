package com.kaedezzz.mcwechatnotifier;

import com.google.gson.Gson;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.function.LongSupplier;
import java.util.function.Supplier;
import java.util.regex.Pattern;
import java.util.regex.PatternSyntaxException;

/**
 * Pure-Java notification service handling formatting, cooldowns, regex filtering,
 * async dispatch, retries, and HTTP delivery to WeCom / PushPlus / Generic Webhooks.
 */
public class NotifierService {
    private static final Logger LOGGER = LoggerFactory.getLogger(NotifierService.class);
    private static final DateTimeFormatter TIME_FORMATTER =
            DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");
    private static final String PUSHPLUS_ENDPOINT = "https://www.pushplus.plus/send";
    private static final Gson GSON = new Gson();

    private final HttpClient httpClient;
    private final ExecutorService executor;
    private final LongSupplier monoClockMillis;
    private final Supplier<Instant> wallClock;
    private final Map<String, Long> lastJoinNotifiedAt = new ConcurrentHashMap<>();

    public NotifierService() {
        this(
                HttpClient.newBuilder()
                        .connectTimeout(Duration.ofSeconds(10))
                        .build(),
                () -> System.nanoTime() / 1_000_000L,
                Instant::now
        );
    }

    NotifierService(
            HttpClient httpClient,
            LongSupplier monoClockMillis,
            Supplier<Instant> wallClock
    ) {
        this.httpClient = httpClient;
        this.monoClockMillis = monoClockMillis;
        this.wallClock = wallClock;
        this.executor = Executors.newSingleThreadExecutor(r -> {
            Thread t = new Thread(r, "mc-wechat-notifier-worker");
            t.setDaemon(true);
            return t;
        });
    }

    public boolean isIgnoredPlayer(String playerName, List<String> ignorePatterns) {
        if (playerName == null || ignorePatterns == null || ignorePatterns.isEmpty()) {
            return false;
        }
        for (String rawPattern : ignorePatterns) {
            if (rawPattern == null || rawPattern.isBlank()) {
                continue;
            }
            try {
                if (Pattern.compile(rawPattern).matcher(playerName).matches()) {
                    return true;
                }
            } catch (PatternSyntaxException e) {
                if (rawPattern.equals(playerName)) {
                    return true;
                }
            }
        }
        return false;
    }

    public String formatTimestamp(NotifierSettings settings) {
        ZonedDateTime zoned = ZonedDateTime.ofInstant(wallClock.get(), settings.resolveZoneId());
        return TIME_FORMATTER.format(zoned);
    }

    public static String formatOnlineSummary(List<String> onlinePlayers) {
        if (onlinePlayers == null || onlinePlayers.isEmpty()) {
            return "0 人";
        }
        List<String> sorted = new ArrayList<>(onlinePlayers);
        sorted.sort(Comparator.comparing(s -> s.toLowerCase(Locale.ROOT)));
        return sorted.size() + " 人（" + String.join("、", sorted) + "）";
    }

    public static String formatCompactOnlineTitleSuffix(List<String> onlinePlayers) {
        if (onlinePlayers == null || onlinePlayers.isEmpty()) {
            return "在线0人";
        }
        List<String> sorted = new ArrayList<>(onlinePlayers);
        sorted.sort(Comparator.comparing(s -> s.toLowerCase(Locale.ROOT)));
        int maxShown = 4;
        if (sorted.size() <= maxShown) {
            return "在线" + sorted.size() + "人：" + String.join("、", sorted);
        }
        return "在线" + sorted.size() + "人："
                + String.join("、", sorted.subList(0, maxShown)) + "等";
    }

    public NotificationMessage buildJoinMessage(
            NotifierSettings settings,
            String playerName,
            List<String> onlinePlayers
    ) {
        String now = formatTimestamp(settings);
        String onlineSummary = formatOnlineSummary(onlinePlayers);
        String title = "🟢 " + playerName + " 上线了｜" + formatCompactOnlineTitleSuffix(onlinePlayers);
        String markdown = "### 🟢 MC 玩家上线提醒\n"
                + "> **服务器**：" + settings.serverName() + "\n"
                + "> **玩家**：<font color=\"info\">" + playerName + "</font>\n"
                + "> **时间**：" + now + "\n"
                + "> **当前在线**：" + onlineSummary;
        String plainText = "【" + settings.serverName() + "】玩家 " + playerName + " 上线了！\n"
                + "时间：" + now + "\n"
                + "当前在线：" + onlineSummary;
        return new NotificationMessage(title, markdown, plainText);
    }

    public NotificationMessage buildLeaveMessage(
            NotifierSettings settings,
            String playerName,
            List<String> remainingPlayers
    ) {
        String now = formatTimestamp(settings);
        String onlineSummary = formatOnlineSummary(remainingPlayers);
        String title = "⚪ " + playerName + " 下线了｜" + formatCompactOnlineTitleSuffix(remainingPlayers);
        String markdown = "### ⚪ MC 玩家下线提醒\n"
                + "> **服务器**：" + settings.serverName() + "\n"
                + "> **玩家**：<font color=\"comment\">" + playerName + "</font>\n"
                + "> **时间**：" + now + "\n"
                + "> **当前在线**：" + onlineSummary;
        String plainText = "【" + settings.serverName() + "】玩家 " + playerName + " 已下线\n"
                + "时间：" + now + "\n"
                + "当前在线：" + onlineSummary;
        return new NotificationMessage(title, markdown, plainText);
    }

    public NotificationMessage buildServerStatusMessage(NotifierSettings settings, boolean started) {
        String now = formatTimestamp(settings);
        if (started) {
            return new NotificationMessage(
                    "🚀 " + settings.serverName() + " 已启动｜可以进服了",
                    "### 🚀 MC 服务器已启动\n"
                            + "> **服务器**：" + settings.serverName() + "\n"
                            + "> **时间**：" + now + "\n"
                            + "> **状态**：<font color=\"info\">可以进入游戏啦</font>",
                    "【" + settings.serverName() + "】服务器已启动，可以进入游戏啦！（" + now + "）"
            );
        }
        return new NotificationMessage(
                "🛑 " + settings.serverName() + " 正在关闭",
                "### 🛑 MC 服务器正在关闭\n"
                        + "> **服务器**：" + settings.serverName() + "\n"
                        + "> **时间**：" + now + "\n"
                        + "> **状态**：<font color=\"warning\">已停止服务</font>",
                "【" + settings.serverName() + "】服务器正在关闭（" + now + "）"
        );
    }

    public NotificationMessage buildTestMessage(NotifierSettings settings, List<String> onlinePlayers) {
        String now = formatTimestamp(settings);
        String onlineSummary = formatOnlineSummary(onlinePlayers);
        return new NotificationMessage(
                "✅ 通知测试成功｜" + formatCompactOnlineTitleSuffix(onlinePlayers),
                "### ✅ MC 上线通知 Mod 配置成功\n"
                        + "> **服务器**：" + settings.serverName() + "\n"
                        + "> **测试时间**：" + now + "\n"
                        + "> **当前在线**：" + onlineSummary,
                "【" + settings.serverName() + "】通知测试成功！\n"
                        + "测试时间：" + now + "\n"
                        + "当前在线：" + onlineSummary
        );
    }

    public boolean handlePlayerJoin(
            NotifierSettings settings,
            String playerName,
            List<String> onlinePlayers
    ) {
        if (!settings.notifyJoin()) {
            return false;
        }
        if (isIgnoredPlayer(playerName, settings.ignorePlayers())) {
            LOGGER.debug("Ignoring join notification for player {}", playerName);
            return false;
        }
        long nowMs = monoClockMillis.getAsLong();
        long cooldownMs = Math.max(0L, settings.joinCooldownSeconds()) * 1000L;
        if (cooldownMs > 0) {
            Long lastMs = lastJoinNotifiedAt.get(playerName);
            if (lastMs != null && (nowMs - lastMs) < cooldownMs) {
                LOGGER.info("Skipping duplicate join notification for {} within {}s cooldown",
                        playerName, settings.joinCooldownSeconds());
                return false;
            }
        }
        lastJoinNotifiedAt.put(playerName, nowMs);
        NotificationMessage msg = buildJoinMessage(settings, playerName, onlinePlayers);
        sendAsync(settings, msg);
        return true;
    }

    public boolean handlePlayerLeave(
            NotifierSettings settings,
            String playerName,
            List<String> remainingPlayers
    ) {
        if (!settings.notifyLeave()) {
            return false;
        }
        if (isIgnoredPlayer(playerName, settings.ignorePlayers())) {
            return false;
        }
        NotificationMessage msg = buildLeaveMessage(settings, playerName, remainingPlayers);
        sendAsync(settings, msg);
        return true;
    }

    public void handleServerStarted(NotifierSettings settings) {
        lastJoinNotifiedAt.clear();
        if (!settings.notifyServerStart()) {
            return;
        }
        sendAsync(settings, buildServerStatusMessage(settings, true));
    }

    public void handleServerStopping(NotifierSettings settings) {
        if (settings.notifyServerStop() && settings.hasAnyConfiguredChannel()) {
            try {
                sendSync(settings, buildServerStatusMessage(settings, false));
            } catch (Exception e) {
                LOGGER.warn("Failed to send server-stopping notification: {}", e.getMessage());
            }
        }
    }

    public void sendAsync(NotifierSettings settings, NotificationMessage message) {
        if (!settings.hasAnyConfiguredChannel()) {
            LOGGER.warn("MC WeChat Notifier: 尚未配置有效的通知渠道，请在 config/mc_wechat_notifier-common.toml 中填入企业微信 webhook 地址。");
            return;
        }
        executor.submit(() -> {
            try {
                sendSync(settings, message);
                LOGGER.info("MC WeChat Notifier sent: {}", message.title());
            } catch (Exception e) {
                LOGGER.error("MC WeChat Notifier failed to send '{}': {}", message.title(), e.getMessage());
            }
        });
    }

    public List<String> sendSync(NotifierSettings settings, NotificationMessage message)
            throws IOException {
        List<String> sentChannels = new ArrayList<>();
        List<String> errors = new ArrayList<>();

        if (settings.isWeComConfigured()) {
            try {
                sendWithRetry(settings, "wecom", () -> sendWeCom(settings, message));
                sentChannels.add("wecom");
            } catch (Exception e) {
                errors.add("[wecom] " + e.getMessage());
            }
        }

        if (settings.isPushPlusConfigured()) {
            try {
                sendWithRetry(settings, "pushplus", () -> sendPushPlus(settings, message));
                sentChannels.add("pushplus");
            } catch (Exception e) {
                errors.add("[pushplus] " + e.getMessage());
            }
        }

        if (settings.isCustomWebhookConfigured()) {
            try {
                sendWithRetry(settings, "webhook", () -> sendCustomWebhook(settings, message));
                sentChannels.add("webhook");
            } catch (Exception e) {
                errors.add("[webhook] " + e.getMessage());
            }
        }

        if (sentChannels.isEmpty() && errors.isEmpty()) {
            throw new IOException("尚未配置任何有效的通知渠道（请检查 config/mc_wechat_notifier-common.toml）");
        }
        if (!errors.isEmpty()) {
            throw new IOException(String.join("; ", errors));
        }
        return sentChannels;
    }

    public Map<String, Object> buildWeComPayload(
            NotifierSettings settings,
            NotificationMessage message
    ) {
        boolean hasMobiles = settings.wecomMentionedMobiles() != null
                && !settings.wecomMentionedMobiles().isEmpty();
        boolean useText = "text".equalsIgnoreCase(settings.wecomMsgType())
                || settings.wecomMentionAll()
                || hasMobiles;

        Map<String, Object> root = new LinkedHashMap<>();
        if (useText) {
            Map<String, Object> textBody = new LinkedHashMap<>();
            textBody.put("content", message.plainText());
            if (settings.wecomMentionAll()) {
                textBody.put("mentioned_list", List.of("@all"));
            }
            if (hasMobiles) {
                textBody.put("mentioned_mobile_list", settings.wecomMentionedMobiles());
            }
            root.put("msgtype", "text");
            root.put("text", textBody);
        } else {
            Map<String, Object> mdBody = new LinkedHashMap<>();
            mdBody.put("content", message.markdown());
            root.put("msgtype", "markdown");
            root.put("markdown", mdBody);
        }
        return root;
    }

    private void sendWeCom(NotifierSettings settings, NotificationMessage message)
            throws IOException, InterruptedException {
        String json = GSON.toJson(buildWeComPayload(settings, message));
        HttpResponse<String> response = postJson(
                settings.wecomWebhookUrl(), json, settings.timeoutSeconds());

        if (response.statusCode() < 200 || response.statusCode() >= 300) {
            throw new IOException("HTTP " + response.statusCode() + ": " + truncate(response.body()));
        }
        JsonObject parsed = parseJsonObject(response.body(), "企业微信");
        JsonElement errcodeEl = parsed.get("errcode");
        if (errcodeEl == null || errcodeEl.getAsInt() != 0) {
            String errmsg = parsed.has("errmsg") ? parsed.get("errmsg").getAsString() : "unknown";
            throw new IOException("企业微信 API 错误 errcode=" + errcodeEl + ", errmsg=" + errmsg);
        }
    }

    private void sendPushPlus(NotifierSettings settings, NotificationMessage message)
            throws IOException, InterruptedException {
        String template = settings.pushplusTemplate() == null || settings.pushplusTemplate().isBlank()
                ? "markdown"
                : settings.pushplusTemplate();
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("token", settings.pushplusToken());
        payload.put("title", message.title());
        payload.put("content", "markdown".equalsIgnoreCase(template) ? message.markdown() : message.plainText());
        payload.put("template", template);
        if (settings.pushplusTopic() != null && !settings.pushplusTopic().isBlank()) {
            payload.put("topic", settings.pushplusTopic());
        }

        HttpResponse<String> response = postJson(
                PUSHPLUS_ENDPOINT, GSON.toJson(payload), settings.timeoutSeconds());
        if (response.statusCode() < 200 || response.statusCode() >= 300) {
            throw new IOException("HTTP " + response.statusCode() + ": " + truncate(response.body()));
        }
        JsonObject parsed = parseJsonObject(response.body(), "PushPlus");
        JsonElement codeEl = parsed.get("code");
        if (codeEl == null || codeEl.getAsInt() != 200) {
            String msg = parsed.has("msg") ? parsed.get("msg").getAsString() : "unknown";
            throw new IOException("PushPlus 错误 code=" + codeEl + ", msg=" + msg);
        }
    }

    private void sendCustomWebhook(NotifierSettings settings, NotificationMessage message)
            throws IOException, InterruptedException {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("title", message.title());
        payload.put("text", message.plainText());
        payload.put("markdown", message.markdown());
        HttpResponse<String> response = postJson(
                settings.customWebhookUrl(), GSON.toJson(payload), settings.timeoutSeconds());
        if (response.statusCode() < 200 || response.statusCode() >= 300) {
            throw new IOException("HTTP " + response.statusCode() + ": " + truncate(response.body()));
        }
    }

    private HttpResponse<String> postJson(String url, String jsonBody, int timeoutSeconds)
            throws IOException, InterruptedException {
        HttpRequest request = HttpRequest.newBuilder()
                .uri(URI.create(url.trim()))
                .timeout(Duration.ofSeconds(Math.max(1, timeoutSeconds)))
                .header("Content-Type", "application/json; charset=utf-8")
                .header("User-Agent", "mc-wechat-notifier-neoforge/1.0.0")
                .POST(HttpRequest.BodyPublishers.ofString(jsonBody, StandardCharsets.UTF_8))
                .build();
        return httpClient.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    }

    private void sendWithRetry(
            NotifierSettings settings,
            String channelName,
            ThrowingAction action
    ) throws Exception {
        int maxAttempts = Math.max(1, settings.maxRetryAttempts());
        long baseBackoffMs = Math.max(0L, settings.retryBackoffSeconds()) * 1000L;
        Exception lastException = null;

        for (int attempt = 1; attempt <= maxAttempts; attempt++) {
            try {
                action.run();
                return;
            } catch (Exception e) {
                lastException = e;
                if (attempt < maxAttempts) {
                    long sleepMs = baseBackoffMs * (1L << (attempt - 1));
                    LOGGER.warn("Channel [{}] failed (attempt {}/{}), retrying in {}ms: {}",
                            channelName, attempt, maxAttempts, sleepMs, e.getMessage());
                    if (sleepMs > 0) {
                        Thread.sleep(sleepMs);
                    }
                }
            }
        }
        throw lastException;
    }

    private static JsonObject parseJsonObject(String raw, String providerName) throws IOException {
        try {
            JsonElement el = JsonParser.parseString(raw);
            if (!el.isJsonObject()) {
                throw new IOException(providerName + "返回非 JSON 对象: " + truncate(raw));
            }
            return el.getAsJsonObject();
        } catch (RuntimeException e) {
            throw new IOException(providerName + "返回非 JSON 响应: " + truncate(raw), e);
        }
    }

    private static String truncate(String s) {
        if (s == null) {
            return "";
        }
        return s.length() > 300 ? s.substring(0, 300) + "..." : s;
    }

    public void shutdown() {
        executor.shutdown();
        try {
            if (!executor.awaitTermination(3, TimeUnit.SECONDS)) {
                executor.shutdownNow();
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            executor.shutdownNow();
        }
    }

    @FunctionalInterface
    private interface ThrowingAction {
        void run() throws Exception;
    }
}
