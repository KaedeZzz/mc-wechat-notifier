"""Pluggable notification channels (WeCom Webhook, PushPlus, Generic Webhook) and async dispatcher."""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from .config import RetryConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class NotificationMessage:
    title: str
    markdown: str
    plain_text: str


class NotificationError(RuntimeError):
    """Raised when a notification channel fails to deliver a message."""


class BaseNotifier(ABC):
    name: str

    @abstractmethod
    def send(self, message: NotificationMessage) -> None:
        """Send a notification message synchronously or raise NotificationError."""


def _post_json(
    url: str,
    payload: dict[str, Any],
    timeout_seconds: float = 10.0,
    headers: dict[str, str] | None = None,
) -> tuple[int, str]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "mc-wechat-notifier/1.0",
    }
    if headers:
        req_headers.update(headers)

    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            status = getattr(resp, "status", resp.getcode())
            resp_text = resp.read().decode("utf-8", errors="replace")
            return status, resp_text
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise NotificationError(
            f"HTTP {exc.code} 请求失败: {err_body[:300]}"
        ) from exc
    except urllib.error.URLError as exc:
        raise NotificationError(f"网络请求失败: {exc.reason}") from exc
    except TimeoutError as exc:
        raise NotificationError("请求超时") from exc


class WeComNotifier(BaseNotifier):
    """Enterprise WeChat (企业微信) Group Robot Webhook notifier."""

    def __init__(
        self,
        webhook_url: str,
        msgtype: str = "markdown",
        mention_all: bool = False,
        mentioned_mobile_list: list[str] | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not webhook_url or "YOUR_KEY_HERE" in webhook_url:
            raise ValueError("请先在配置文件中填写真实的企业微信机器人 webhook_url")
        self.name = "wecom"
        self.webhook_url = webhook_url
        self.msgtype = msgtype
        self.mention_all = mention_all
        self.mentioned_mobile_list = mentioned_mobile_list or []
        self.timeout_seconds = timeout_seconds

    def build_payload(self, message: NotificationMessage) -> dict[str, Any]:
        # WeCom's markdown message type does not support @mentions; automatically
        # use text mode when mention_all or mentioned_mobile_list is configured.
        use_text = (
            self.msgtype == "text"
            or self.mention_all
            or bool(self.mentioned_mobile_list)
        )
        if use_text:
            text_body: dict[str, Any] = {"content": message.plain_text}
            if self.mention_all:
                text_body["mentioned_list"] = ["@all"]
            if self.mentioned_mobile_list:
                text_body["mentioned_mobile_list"] = list(self.mentioned_mobile_list)
            return {"msgtype": "text", "text": text_body}

        return {
            "msgtype": "markdown",
            "markdown": {"content": message.markdown},
        }

    def send(self, message: NotificationMessage) -> None:
        payload = self.build_payload(message)
        status, resp_text = _post_json(
            self.webhook_url, payload, timeout_seconds=self.timeout_seconds
        )
        if not (200 <= status < 300):
            raise NotificationError(f"企业微信返回 HTTP {status}: {resp_text[:300]}")

        try:
            data = json.loads(resp_text)
        except json.JSONDecodeError as exc:
            raise NotificationError(
                f"企业微信返回非 JSON 响应: {resp_text[:200]}"
            ) from exc

        errcode = data.get("errcode")
        if errcode != 0:
            raise NotificationError(
                f"企业微信 API 错误 errcode={errcode}, errmsg={data.get('errmsg')}"
            )


class PushPlusNotifier(BaseNotifier):
    """PushPlus one-to-many WeChat official account push notifier."""

    ENDPOINT = "https://www.pushplus.plus/send"

    def __init__(
        self,
        token: str,
        topic: str = "",
        template: str = "markdown",
        timeout_seconds: float = 10.0,
    ) -> None:
        if not token or token == "YOUR_PUSHPLUS_TOKEN":
            raise ValueError("请先在配置文件中填写真实的 PushPlus token")
        self.name = "pushplus"
        self.token = token
        self.topic = topic
        self.template = template
        self.timeout_seconds = timeout_seconds

    def send(self, message: NotificationMessage) -> None:
        content = message.markdown if self.template == "markdown" else message.plain_text
        payload: dict[str, Any] = {
            "token": self.token,
            "title": message.title,
            "content": content,
            "template": self.template,
        }
        if self.topic:
            payload["topic"] = self.topic

        status, resp_text = _post_json(
            self.ENDPOINT, payload, timeout_seconds=self.timeout_seconds
        )
        if not (200 <= status < 300):
            raise NotificationError(f"PushPlus 返回 HTTP {status}: {resp_text[:300]}")

        try:
            data = json.loads(resp_text)
        except json.JSONDecodeError as exc:
            raise NotificationError(
                f"PushPlus 返回非 JSON 响应: {resp_text[:200]}"
            ) from exc

        if data.get("code") != 200:
            raise NotificationError(
                f"PushPlus 错误 code={data.get('code')}, msg={data.get('msg')}"
            )


class GenericWebhookNotifier(BaseNotifier):
    """Generic HTTP JSON webhook notifier for custom bots or bridges."""

    def __init__(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not url:
            raise ValueError("generic webhook 的 url 不能为空")
        self.name = "webhook"
        self.url = url
        self.headers = headers or {}
        self.timeout_seconds = timeout_seconds

    def send(self, message: NotificationMessage) -> None:
        payload = {
            "title": message.title,
            "text": message.plain_text,
            "markdown": message.markdown,
        }
        status, resp_text = _post_json(
            self.url,
            payload,
            timeout_seconds=self.timeout_seconds,
            headers=self.headers,
        )
        if not (200 <= status < 300):
            raise NotificationError(f"Webhook 返回 HTTP {status}: {resp_text[:300]}")


def build_notifiers(notifier_configs: list[dict[str, Any]]) -> list[BaseNotifier]:
    """Instantiate all enabled notifiers from config."""
    result: list[BaseNotifier] = []
    for raw in notifier_configs:
        if not raw.get("enabled", True):
            continue
        kind = str(raw.get("type", "")).strip().lower()
        timeout = float(raw.get("timeout_seconds", 10.0))

        if kind == "wecom":
            result.append(
                WeComNotifier(
                    webhook_url=str(raw.get("webhook_url", "")).strip(),
                    msgtype=str(raw.get("msgtype", "markdown")).strip().lower(),
                    mention_all=bool(raw.get("mention_all", False)),
                    mentioned_mobile_list=list(raw.get("mentioned_mobile_list", [])),
                    timeout_seconds=timeout,
                )
            )
        elif kind == "pushplus":
            result.append(
                PushPlusNotifier(
                    token=str(raw.get("token", "")).strip(),
                    topic=str(raw.get("topic", "")).strip(),
                    template=str(raw.get("template", "markdown")).strip().lower(),
                    timeout_seconds=timeout,
                )
            )
        elif kind == "webhook":
            result.append(
                GenericWebhookNotifier(
                    url=str(raw.get("url", "")).strip(),
                    headers=dict(raw.get("headers", {})),
                    timeout_seconds=timeout,
                )
            )
        else:
            raise ValueError(f"不支持的通知渠道类型: {kind}")

    if not result:
        raise ValueError("至少需要启用一个通知渠道（例如 wecom 或 pushplus）")
    return result


class NotificationDispatcher:
    """Delivers notifications in a background thread with retry and backoff."""

    def __init__(
        self,
        notifiers: list[BaseNotifier],
        retry: RetryConfig | None = None,
    ) -> None:
        self.notifiers = notifiers
        self.retry = retry or RetryConfig()
        self._queue: queue.Queue[NotificationMessage | None] = queue.Queue()
        self._worker: threading.Thread | None = None

    def start(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        self._worker = threading.Thread(
            target=self._run_loop, name="notifier-worker", daemon=True
        )
        self._worker.start()

    def enqueue(self, message: NotificationMessage) -> None:
        self._queue.put(message)

    def send_sync(self, message: NotificationMessage) -> None:
        """Send synchronously to all notifiers; raise on first failure after retries."""
        errors: list[str] = []
        for notifier in self.notifiers:
            try:
                self._send_with_retry(notifier, message)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"[{notifier.name}] {exc}")
        if errors:
            raise NotificationError("; ".join(errors))

    def stop(self, timeout_seconds: float = 5.0) -> None:
        if self._worker is None:
            return
        self._queue.put(None)
        self._worker.join(timeout=timeout_seconds)

    def _run_loop(self) -> None:
        while True:
            message = self._queue.get()
            try:
                if message is None:
                    return
                for notifier in self.notifiers:
                    try:
                        self._send_with_retry(notifier, message)
                        logger.info("已发送通知 [%s]: %s", notifier.name, message.title)
                    except Exception as exc:  # noqa: BLE001
                        logger.error(
                            "通知发送最终失败 [%s]: %s", notifier.name, exc
                        )
            finally:
                self._queue.task_done()

    def _send_with_retry(
        self, notifier: BaseNotifier, message: NotificationMessage
    ) -> None:
        attempts = max(1, self.retry.max_attempts)
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                notifier.send(message)
                return
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < attempts:
                    sleep_s = self.retry.backoff_seconds * (2 ** (attempt - 1))
                    logger.warning(
                        "通知发送失败 [%s] (第 %d/%d 次)，%.1fs 后重试: %s",
                        notifier.name,
                        attempt,
                        attempts,
                        sleep_s,
                        exc,
                    )
                    time.sleep(sleep_s)
        assert last_error is not None
        raise last_error
