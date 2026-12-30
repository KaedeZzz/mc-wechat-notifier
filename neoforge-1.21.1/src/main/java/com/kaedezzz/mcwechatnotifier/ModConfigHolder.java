package com.kaedezzz.mcwechatnotifier;

import net.neoforged.neoforge.common.ModConfigSpec;

import java.util.List;

/**
 * NeoForge TOML configuration file generated at: config/mc_wechat_notifier-common.toml
 */
public final class ModConfigHolder {
    private static final ModConfigSpec.Builder BUILDER = new ModConfigSpec.Builder();

    public static final ModConfigSpec.ConfigValue<String> SERVER_NAME;
    public static final ModConfigSpec.ConfigValue<String> TIMEZONE;
    public static final ModConfigSpec.BooleanValue NOTIFY_JOIN;
    public static final ModConfigSpec.BooleanValue NOTIFY_LEAVE;
    public static final ModConfigSpec.BooleanValue NOTIFY_SERVER_START;
    public static final ModConfigSpec.BooleanValue NOTIFY_SERVER_STOP;
    public static final ModConfigSpec.IntValue JOIN_COOLDOWN_SECONDS;
    public static final ModConfigSpec.ConfigValue<List<? extends String>> IGNORE_PLAYERS;

    public static final ModConfigSpec.BooleanValue WECOM_ENABLED;
    public static final ModConfigSpec.ConfigValue<String> WECOM_WEBHOOK_URL;
    public static final ModConfigSpec.ConfigValue<String> WECOM_MSG_TYPE;
    public static final ModConfigSpec.BooleanValue WECOM_MENTION_ALL;
    public static final ModConfigSpec.ConfigValue<List<? extends String>> WECOM_MENTIONED_MOBILES;

    public static final ModConfigSpec.BooleanValue PUSHPLUS_ENABLED;
    public static final ModConfigSpec.ConfigValue<String> PUSHPLUS_TOKEN;
    public static final ModConfigSpec.ConfigValue<String> PUSHPLUS_TOPIC;
    public static final ModConfigSpec.ConfigValue<String> PUSHPLUS_TEMPLATE;

    public static final ModConfigSpec.BooleanValue CUSTOM_WEBHOOK_ENABLED;
    public static final ModConfigSpec.ConfigValue<String> CUSTOM_WEBHOOK_URL;

    public static final ModConfigSpec.IntValue TIMEOUT_SECONDS;
    public static final ModConfigSpec.IntValue MAX_RETRY_ATTEMPTS;
    public static final ModConfigSpec.IntValue RETRY_BACKOFF_SECONDS;

    public static final ModConfigSpec SPEC;

    static {
        BUILDER.comment("基础设置 / General Settings").push("general");
        SERVER_NAME = BUILDER
                .comment("显示在微信通知里的服务器名称 / Server display name in notifications")
                .define("serverName", "我的 MC 模组服");
        TIMEZONE = BUILDER
                .comment("通知时间所用的时区（DatHost 云服务器默认为 UTC，保持 Asia/Shanghai 即可显示北京时间）")
                .define("timezone", "Asia/Shanghai");
        NOTIFY_JOIN = BUILDER
                .comment("玩家上线时发送通知 / Send notification when a player joins")
                .define("notifyJoin", true);
        NOTIFY_LEAVE = BUILDER
                .comment("玩家下线时是否也发送通知 / Send notification when a player leaves")
                .define("notifyLeave", false);
        NOTIFY_SERVER_START = BUILDER
                .comment("服务器启动完成时发送通知 / Send notification when server finishes starting")
                .define("notifyServerStart", false);
        NOTIFY_SERVER_STOP = BUILDER
                .comment("服务器关闭时发送通知 / Send notification when server stops")
                .define("notifyServerStop", false);
        JOIN_COOLDOWN_SECONDS = BUILDER
                .comment("同一玩家短时间内掉线重连的冷却秒数（默认 600 秒即 10 分钟，0 为关闭）/ Per-player reconnect cooldown in seconds")
                .defineInRange("joinCooldownSeconds", 600, 0, 86400);
        IGNORE_PLAYERS = BUILDER
                .comment("忽略的玩家名（支持正则表达式，如 [\"bot_.*\"]）/ Player name regexes to ignore")
                .defineListAllowEmpty("ignorePlayers", List.of(), () -> "", o -> o instanceof String);
        BUILDER.pop();

        BUILDER.comment("企业微信群机器人（推荐） / Enterprise WeChat (WeCom) Group Robot Webhook").push("wecom");
        WECOM_ENABLED = BUILDER
                .comment("是否启用企业微信群机器人推送")
                .define("enabled", true);
        WECOM_WEBHOOK_URL = BUILDER
                .comment("请替换为你从企业微信群机器人复制的 Webhook 地址")
                .define("webhookUrl", "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_KEY_HERE");
        WECOM_MSG_TYPE = BUILDER
                .comment("消息格式: \"markdown\"（推荐，彩色卡片）或 \"text\"（纯文本）")
                .define("msgType", "markdown");
        WECOM_MENTION_ALL = BUILDER
                .comment("设为 true 时自动切换为 text 模式并 @所有人")
                .define("mentionAll", false);
        WECOM_MENTIONED_MOBILES = BUILDER
                .comment("需要 @ 的群成员手机号列表（非空时自动切换为 text 模式）")
                .defineListAllowEmpty("mentionedMobiles", List.of(), () -> "", o -> o instanceof String);
        BUILDER.pop();

        BUILDER.comment("PushPlus 一对多微信推送（可选备选） / PushPlus Optional Channel").push("pushplus");
        PUSHPLUS_ENABLED = BUILDER
                .comment("是否启用 PushPlus 公众号推送")
                .define("enabled", false);
        PUSHPLUS_TOKEN = BUILDER
                .comment("PushPlus Token")
                .define("token", "YOUR_PUSHPLUS_TOKEN");
        PUSHPLUS_TOPIC = BUILDER
                .comment("PushPlus 群组编码（留空则只发给自己）")
                .define("topic", "");
        PUSHPLUS_TEMPLATE = BUILDER
                .comment("PushPlus 消息模板: txt（推荐，排版干净） / markdown / html")
                .define("template", "txt");
        BUILDER.pop();

        BUILDER.comment("通用自定义 Webhook（可选） / Generic Custom Webhook").push("custom_webhook");
        CUSTOM_WEBHOOK_ENABLED = BUILDER
                .comment("是否启用通用 JSON Webhook")
                .define("enabled", false);
        CUSTOM_WEBHOOK_URL = BUILDER
                .comment("目标 HTTP(S) URL，会 POST {title, text, markdown}")
                .define("url", "");
        BUILDER.pop();

        BUILDER.comment("网络重试设置 / Network & Retry Settings").push("network");
        TIMEOUT_SECONDS = BUILDER
                .comment("HTTP 请求超时秒数")
                .defineInRange("timeoutSeconds", 10, 1, 60);
        MAX_RETRY_ATTEMPTS = BUILDER
                .comment("发送失败后的最大尝试次数")
                .defineInRange("maxRetryAttempts", 3, 1, 10);
        RETRY_BACKOFF_SECONDS = BUILDER
                .comment("重试初始等待秒数（指数退避）")
                .defineInRange("retryBackoffSeconds", 2, 0, 30);
        BUILDER.pop();

        SPEC = BUILDER.build();
    }

    private ModConfigHolder() {
    }

    public static NotifierSettings snapshot() {
        return new NotifierSettings(
                SERVER_NAME.get(),
                TIMEZONE.get(),
                NOTIFY_JOIN.get(),
                NOTIFY_LEAVE.get(),
                NOTIFY_SERVER_START.get(),
                NOTIFY_SERVER_STOP.get(),
                JOIN_COOLDOWN_SECONDS.get(),
                IGNORE_PLAYERS.get().stream().map(Object::toString).toList(),
                WECOM_ENABLED.get(),
                WECOM_WEBHOOK_URL.get(),
                WECOM_MSG_TYPE.get(),
                WECOM_MENTION_ALL.get(),
                WECOM_MENTIONED_MOBILES.get().stream().map(Object::toString).toList(),
                PUSHPLUS_ENABLED.get(),
                PUSHPLUS_TOKEN.get(),
                PUSHPLUS_TOPIC.get(),
                PUSHPLUS_TEMPLATE.get(),
                CUSTOM_WEBHOOK_ENABLED.get(),
                CUSTOM_WEBHOOK_URL.get(),
                TIMEOUT_SECONDS.get(),
                MAX_RETRY_ATTEMPTS.get(),
                RETRY_BACKOFF_SECONDS.get()
        );
    }
}
