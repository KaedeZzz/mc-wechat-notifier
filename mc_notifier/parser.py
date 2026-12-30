"""Minecraft Java Edition (Vanilla / Fabric / Forge / NeoForge) log line parser."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class EventType(str, Enum):
    PLAYER_JOIN = "player_join"
    PLAYER_LEAVE = "player_leave"
    SERVER_STARTING = "server_starting"
    SERVER_STARTED = "server_started"
    SERVER_STOPPING = "server_stopping"


@dataclass(frozen=True)
class LogEvent:
    event_type: EventType
    raw_line: str
    player: str | None = None
    timestamp_str: str | None = None


# Strip ANSI escape sequences if logs come from a colored wrapper/panel.
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# Matches Vanilla, Fabric, Forge, NeoForge, Paper, Spigot log headers:
# - [12:34:56] [Server thread/INFO]: Steve joined the game
# - [30Dec2026 12:34:56.789] [Server thread/INFO] [net.minecraft.server.MinecraftServer/]: Steve joined the game
# - [12:34:56] [Server thread/INFO] (MinecraftServer) Steve joined the game
STANDARD_HEADER_RE = re.compile(
    r"^\[(?P<ts>[^\]]+)\]\s+"
    r"\[(?P<thread>[^/\]]+)/(?P<level>INFO|WARN)\]"
    r"(?:\s+(?:\[[^\]]*\]|\([^)]*\)))?"
    r":?\s+(?P<msg>.+)$"
)

# Matches compact Paper/Spigot headers like: [12:34:56 INFO]: Steve joined the game
COMPACT_HEADER_RE = re.compile(
    r"^\[(?P<ts>[^\]]+?)\s+(?P<level>INFO|WARN)\]:\s+(?P<msg>.+)$"
)

# Disallow spaces and chat punctuation (< > [ ] : * \ / ( )) so player chat
# like "<Alex> Steve joined the game" or "* Steve joined the game" can never spoof joins.
PLAYER_NAME_PATTERN = r"[^\s<>\[\]:*\\/()]{1,32}"

PLAYER_JOIN_RE = re.compile(
    rf"^(?P<player>{PLAYER_NAME_PATTERN})"
    r"(?:\s+\(formerly known as [^)]+\))?"
    r"\s+joined the game$"
)

PLAYER_LEAVE_RE = re.compile(
    rf"^(?P<player>{PLAYER_NAME_PATTERN})\s+left the game$"
)

SERVER_STARTING_RE = re.compile(
    r"^Starting minecraft server version\b", re.IGNORECASE
)
SERVER_STARTED_RE = re.compile(
    r'^Done \([0-9.]+s\)! For help, type "help"', re.IGNORECASE
)
SERVER_STOPPING_RE = re.compile(
    r"^Stopping (?:the )?server$", re.IGNORECASE
)


def strip_ansi(line: str) -> str:
    return ANSI_ESCAPE_RE.sub("", line)


def parse_log_line(line: str) -> LogEvent | None:
    """Parse a single Minecraft server log line into a LogEvent, or None."""
    cleaned = strip_ansi(line).strip()
    if not cleaned:
        return None

    timestamp_str: str | None = None
    msg: str | None = None

    match = STANDARD_HEADER_RE.match(cleaned)
    if match:
        thread = match.group("thread")
        if "chat" in thread.lower():
            return None
        timestamp_str = match.group("ts")
        msg = match.group("msg").strip()
    else:
        compact = COMPACT_HEADER_RE.match(cleaned)
        if not compact:
            return None
        timestamp_str = compact.group("ts")
        msg = compact.group("msg").strip()

    if not msg:
        return None

    join_match = PLAYER_JOIN_RE.match(msg)
    if join_match:
        return LogEvent(
            event_type=EventType.PLAYER_JOIN,
            player=join_match.group("player"),
            raw_line=cleaned,
            timestamp_str=timestamp_str,
        )

    leave_match = PLAYER_LEAVE_RE.match(msg)
    if leave_match:
        return LogEvent(
            event_type=EventType.PLAYER_LEAVE,
            player=leave_match.group("player"),
            raw_line=cleaned,
            timestamp_str=timestamp_str,
        )

    if SERVER_STARTING_RE.match(msg):
        return LogEvent(
            event_type=EventType.SERVER_STARTING,
            raw_line=cleaned,
            timestamp_str=timestamp_str,
        )

    if SERVER_STARTED_RE.match(msg):
        return LogEvent(
            event_type=EventType.SERVER_STARTED,
            raw_line=cleaned,
            timestamp_str=timestamp_str,
        )

    if SERVER_STOPPING_RE.match(msg):
        return LogEvent(
            event_type=EventType.SERVER_STOPPING,
            raw_line=cleaned,
            timestamp_str=timestamp_str,
        )

    return None
