"""Core application controller: state tracking, formatting, cooldowns, and daemon loop."""

from __future__ import annotations

import logging
import re
import signal
import threading
import time
from datetime import datetime
from typing import Callable

from .config import AppConfig
from .notifiers import NotificationDispatcher, NotificationMessage, build_notifiers
from .parser import EventType, LogEvent, parse_log_line
from .tailer import LogTailer

logger = logging.getLogger(__name__)


class MinecraftMonitorApp:
    """Monitors Minecraft logs, tracks online players, and dispatches notifications."""

    def __init__(
        self,
        config: AppConfig,
        dispatcher: NotificationDispatcher | None = None,
        clock: Callable[[], float] | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self.config = config
        self.dispatcher = dispatcher or NotificationDispatcher(
            build_notifiers(config.notifiers), retry=config.retry
        )
        self._clock = clock or time.monotonic
        self._now_fn = now_fn or datetime.now
        self._ignore_patterns = [re.compile(p) for p in config.ignore_players]

        self.online_players: set[str] = set()
        self._last_join_notified: dict[str, float] = {}
        self._stop_event = threading.Event()

    def is_ignored_player(self, player: str) -> bool:
        return any(pattern.fullmatch(player) for pattern in self._ignore_patterns)

    def reconstruct_online_players(self, lines: list[str]) -> None:
        """Rebuild current online player set from existing latest.log without notifying."""
        self.online_players.clear()
        for line in lines:
            event = parse_log_line(line)
            if event is None:
                continue
            if event.event_type in (EventType.SERVER_STARTING, EventType.SERVER_STOPPING):
                self.online_players.clear()
            elif event.event_type == EventType.PLAYER_JOIN and event.player:
                if not self.is_ignored_player(event.player):
                    self.online_players.add(event.player)
            elif event.event_type == EventType.PLAYER_LEAVE and event.player:
                self.online_players.discard(event.player)

        if self.online_players:
            logger.info(
                "从现有日志恢复当前在线玩家 (%d 人): %s",
                len(self.online_players),
                ", ".join(sorted(self.online_players)),
            )

    def format_online_summary(self) -> str:
        count = len(self.online_players)
        if count == 0:
            return "0 人"
        names = "、".join(sorted(self.online_players))
        return f"{count} 人（{names}）"

    def format_compact_online_title_suffix(self) -> str:
        count = len(self.online_players)
        if count == 0:
            return "在线0人"
        sorted_names = sorted(self.online_players, key=str.lower)
        if count <= 4:
            return f"在线{count}人：{'、'.join(sorted_names)}"
        return f"在线{count}人：{'、'.join(sorted_names[:4])}等"

    def build_join_message(self, player: str) -> NotificationMessage:
        now_str = self._now_fn().strftime("%Y-%m-%d %H:%M:%S")
        online_summary = self.format_online_summary()
        title = f"🟢 {player} 上线了｜{self.format_compact_online_title_suffix()}"
        markdown = (
            "### 🟢 MC 玩家上线提醒\n"
            f"> **服务器**：{self.config.server_name}\n"
            f'> **玩家**：<font color="info">{player}</font>\n'
            f"> **时间**：{now_str}\n"
            f"> **当前在线**：{online_summary}"
        )
        plain_text = (
            f"【{self.config.server_name}】玩家 {player} 上线了！\n"
            f"时间：{now_str}\n"
            f"当前在线：{online_summary}"
        )
        return NotificationMessage(title=title, markdown=markdown, plain_text=plain_text)

    def build_leave_message(self, player: str) -> NotificationMessage:
        now_str = self._now_fn().strftime("%Y-%m-%d %H:%M:%S")
        online_summary = self.format_online_summary()
        title = f"⚪ {player} 下线了｜{self.format_compact_online_title_suffix()}"
        markdown = (
            "### ⚪ MC 玩家下线提醒\n"
            f"> **服务器**：{self.config.server_name}\n"
            f'> **玩家**：<font color="comment">{player}</font>\n'
            f"> **时间**：{now_str}\n"
            f"> **当前在线**：{online_summary}"
        )
        plain_text = (
            f"【{self.config.server_name}】玩家 {player} 已下线\n"
            f"时间：{now_str}\n"
            f"当前在线：{online_summary}"
        )
        return NotificationMessage(title=title, markdown=markdown, plain_text=plain_text)

    def build_server_status_message(self, started: bool) -> NotificationMessage:
        now_str = self._now_fn().strftime("%Y-%m-%d %H:%M:%S")
        if started:
            title = f"[{self.config.server_name}] 服务器已启动"
            markdown = (
                "### 🚀 MC 服务器已启动\n"
                f"> **服务器**：{self.config.server_name}\n"
                f"> **时间**：{now_str}\n"
                '> **状态**：<font color="info">可以进入游戏啦</font>'
            )
            plain_text = f"【{self.config.server_name}】服务器已启动，可以进入游戏啦！（{now_str}）"
        else:
            title = f"[{self.config.server_name}] 服务器正在关闭"
            markdown = (
                "### 🛑 MC 服务器正在关闭\n"
                f"> **服务器**：{self.config.server_name}\n"
                f"> **时间**：{now_str}\n"
                '> **状态**：<font color="warning">已停止服务</font>'
            )
            plain_text = f"【{self.config.server_name}】服务器正在关闭（{now_str}）"
        return NotificationMessage(title=title, markdown=markdown, plain_text=plain_text)

    def process_line(self, line: str) -> NotificationMessage | None:
        """Process a single newly appended log line and return a message if triggered."""
        event = parse_log_line(line)
        if event is None:
            return None
        return self.process_event(event)

    def process_event(self, event: LogEvent) -> NotificationMessage | None:
        if event.event_type == EventType.SERVER_STARTING:
            self.online_players.clear()
            return None

        if event.event_type == EventType.SERVER_STARTED:
            if self.config.notify_server_start:
                msg = self.build_server_status_message(started=True)
                self.dispatcher.enqueue(msg)
                return msg
            return None

        if event.event_type == EventType.SERVER_STOPPING:
            self.online_players.clear()
            if self.config.notify_server_stop:
                msg = self.build_server_status_message(started=False)
                self.dispatcher.enqueue(msg)
                return msg
            return None

        if event.event_type == EventType.PLAYER_JOIN and event.player:
            player = event.player
            if self.is_ignored_player(player):
                logger.debug("忽略玩家上线事件: %s", player)
                return None

            self.online_players.add(player)
            if not self.config.notify_join:
                return None

            now_mono = self._clock()
            last_sent = self._last_join_notified.get(player)
            cooldown = self.config.join_cooldown_seconds
            if last_sent is not None and (now_mono - last_sent) < cooldown:
                logger.info(
                    "玩家 %s 在 %.0f 秒冷却期内重连，跳过重复通知",
                    player,
                    cooldown,
                )
                return None

            self._last_join_notified[player] = now_mono
            msg = self.build_join_message(player)
            self.dispatcher.enqueue(msg)
            return msg

        if event.event_type == EventType.PLAYER_LEAVE and event.player:
            player = event.player
            if self.is_ignored_player(player):
                return None

            self.online_players.discard(player)
            if not self.config.notify_leave:
                return None

            msg = self.build_leave_message(player)
            self.dispatcher.enqueue(msg)
            return msg

        return None

    def send_test_notification(self) -> None:
        now_str = self._now_fn().strftime("%Y-%m-%d %H:%M:%S")
        msg = NotificationMessage(
            title=f"[{self.config.server_name}] 通知测试成功",
            markdown=(
                "### ✅ MC 上线通知机器人配置成功\n"
                f"> **服务器**：{self.config.server_name}\n"
                f"> **日志路径**：`{self.config.log_path}`\n"
                f"> **测试时间**：{now_str}"
            ),
            plain_text=(
                f"【{self.config.server_name}】通知测试成功！\n"
                f"日志路径：{self.config.log_path}\n"
                f"测试时间：{now_str}"
            ),
        )
        self.dispatcher.send_sync(msg)

    def simulate_player_join(self, player: str) -> None:
        self.online_players.add(player)
        msg = self.build_join_message(player)
        self.dispatcher.send_sync(msg)

    def request_stop(self) -> None:
        self._stop_event.set()

    def run_forever(self) -> None:
        """Start monitoring the log file until interrupted."""
        tailer = LogTailer(self.config.log_path, encoding=self.config.log_encoding)
        reconstruct = (
            self.reconstruct_online_players
            if self.config.reconstruct_online_on_start
            else None
        )

        self.dispatcher.start()
        tailer.start(reconstruct_callback=reconstruct)

        def _handle_signal(signum: int, _frame: object) -> None:
            logger.info("收到退出信号 (%d)，正在优雅停止...", signum)
            self.request_stop()

        try:
            signal.signal(signal.SIGINT, _handle_signal)
            signal.signal(signal.SIGTERM, _handle_signal)
        except ValueError:
            # signal.signal can only be called from main thread.
            pass

        logger.info(
            "MC 通知服务已启动 | 服务器=%s | 日志=%s | 渠道=%s",
            self.config.server_name,
            self.config.log_path,
            ", ".join(n.name for n in self.dispatcher.notifiers),
        )

        try:
            while not self._stop_event.is_set():
                for line in tailer.poll_lines():
                    self.process_line(line)
                self._stop_event.wait(self.config.poll_interval_seconds)
        finally:
            tailer.close()
            self.dispatcher.stop()
            logger.info("MC 通知服务已停止")
