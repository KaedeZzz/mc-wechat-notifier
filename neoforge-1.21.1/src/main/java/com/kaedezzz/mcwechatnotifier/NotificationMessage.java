package com.kaedezzz.mcwechatnotifier;

/**
 * Immutable notification payload supporting both Markdown and plain-text channels.
 */
public record NotificationMessage(String title, String markdown, String plainText) {
}
