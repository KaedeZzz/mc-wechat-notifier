"""Configuration loading, validation, and default template generation."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CONFIG: dict[str, Any] = {
    "server_name": "我的 MC 模组服",
    "log_path": "/path/to/minecraft/logs/latest.log",
    "log_encoding": "utf-8",
    "poll_interval_seconds": 0.5,
    "reconstruct_online_on_start": True,
    "notify_join": True,
    "notify_leave": False,
    "notify_server_start": False,
    "notify_server_stop": False,
    "join_cooldown_seconds": 30,
    "ignore_players": [],
    "notifiers": [
        {
            "type": "wecom",
            "enabled": True,
            "webhook_url": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_KEY_HERE",
            "msgtype": "markdown",
            "mention_all": False,
            "mentioned_mobile_list": [],
            "timeout_seconds": 10,
        },
        {
            "type": "pushplus",
            "enabled": False,
            "token": "YOUR_PUSHPLUS_TOKEN",
            "topic": "",
            "template": "markdown",
            "timeout_seconds": 10,
        },
    ],
    "retry": {
        "max_attempts": 3,
        "backoff_seconds": 2.0,
    },
}


@dataclass(frozen=True)
class RetryConfig:
    max_attempts: int = 3
    backoff_seconds: float = 2.0


@dataclass(frozen=True)
class AppConfig:
    server_name: str
    log_path: Path
    log_encoding: str = "utf-8"
    poll_interval_seconds: float = 0.5
    reconstruct_online_on_start: bool = True
    notify_join: bool = True
    notify_leave: bool = False
    notify_server_start: bool = False
    notify_server_stop: bool = False
    join_cooldown_seconds: float = 30.0
    ignore_players: list[str] = field(default_factory=list)
    notifiers: list[dict[str, Any]] = field(default_factory=list)
    retry: RetryConfig = field(default_factory=RetryConfig)


def write_default_config(target_path: str | Path, overwrite: bool = False) -> Path:
    """Write a starter configuration file to target_path."""
    path = Path(target_path)
    if path.exists() and not overwrite:
        raise FileExistsError(f"配置文件已存在: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def load_config(config_path: str | Path) -> AppConfig:
    """Load and validate configuration from a JSON file."""
    path = Path(config_path)
    if not path.is_file():
        raise FileNotFoundError(
            f"找不到配置文件: {path}（可运行 --init-config {path} 生成示例配置）"
        )

    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("配置文件顶层必须是 JSON 对象")

    log_path_raw = os.environ.get("MC_LOG_PATH") or raw.get("log_path")
    if not log_path_raw or not isinstance(log_path_raw, str):
        raise ValueError("配置项 log_path 不能为空")

    server_name = os.environ.get("MC_SERVER_NAME") or str(
        raw.get("server_name", "Minecraft 服务器")
    )
    poll_interval = float(raw.get("poll_interval_seconds", 0.5))
    if poll_interval <= 0:
        raise ValueError("poll_interval_seconds 必须大于 0")

    join_cooldown = float(raw.get("join_cooldown_seconds", 30.0))
    if join_cooldown < 0:
        raise ValueError("join_cooldown_seconds 不能为负数")

    ignore_players = raw.get("ignore_players", [])
    if not isinstance(ignore_players, list) or not all(
        isinstance(item, str) for item in ignore_players
    ):
        raise ValueError("ignore_players 必须是字符串数组（支持正则表达式）")

    notifiers = raw.get("notifiers", [])
    if not isinstance(notifiers, list):
        raise ValueError("notifiers 必须是数组")

    # Allow env var override for single WeCom webhook convenience (e.g. Docker).
    env_wecom_url = os.environ.get("WECOM_WEBHOOK_URL")
    if env_wecom_url:
        notifiers = [dict(n) for n in notifiers]
        updated = False
        for item in notifiers:
            if item.get("type") == "wecom":
                item["webhook_url"] = env_wecom_url
                item["enabled"] = True
                updated = True
                break
        if not updated:
            notifiers.append(
                {
                    "type": "wecom",
                    "enabled": True,
                    "webhook_url": env_wecom_url,
                    "msgtype": "markdown",
                }
            )

    retry_raw = raw.get("retry", {}) or {}
    retry = RetryConfig(
        max_attempts=max(1, int(retry_raw.get("max_attempts", 3))),
        backoff_seconds=max(0.0, float(retry_raw.get("backoff_seconds", 2.0))),
    )

    return AppConfig(
        server_name=server_name,
        log_path=Path(log_path_raw).expanduser(),
        log_encoding=str(raw.get("log_encoding", "utf-8")),
        poll_interval_seconds=poll_interval,
        reconstruct_online_on_start=bool(
            raw.get("reconstruct_online_on_start", True)
        ),
        notify_join=bool(raw.get("notify_join", True)),
        notify_leave=bool(raw.get("notify_leave", False)),
        notify_server_start=bool(raw.get("notify_server_start", False)),
        notify_server_stop=bool(raw.get("notify_server_stop", False)),
        join_cooldown_seconds=join_cooldown,
        ignore_players=ignore_players,
        notifiers=notifiers,
        retry=retry,
    )
