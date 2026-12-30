"""Rotation-safe, cross-platform log file tailer."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Callable, TextIO

logger = logging.getLogger(__name__)


class LogTailer:
    """Continuously reads appended lines from a log file, handling rotation and truncation."""

    def __init__(self, path: Path, encoding: str = "utf-8") -> None:
        self.path = Path(path)
        self.encoding = encoding
        self._fp: TextIO | None = None
        self._inode: int | None = None
        self._offset: int = 0
        self._buffer: str = ""
        self._missing_logged: bool = False

    def start(
        self,
        reconstruct_callback: Callable[[list[str]], None] | None = None,
    ) -> None:
        """Open the log file at EOF (optionally replaying existing lines for state reconstruction)."""
        if not self.path.exists():
            logger.warning("日志文件尚不存在，等待服务器创建: %s", self.path)
            self._missing_logged = True
            return

        try:
            if reconstruct_callback is not None:
                with self.path.open("r", encoding=self.encoding, errors="replace") as fp:
                    existing_lines = fp.read().splitlines()
                reconstruct_callback(existing_lines)

            self._open_file(seek_end=True)
            self._missing_logged = False
        except OSError as exc:
            logger.warning("初始化读取日志文件失败，稍后自动重试: %s", exc)
            self.close()

    def _open_file(self, *, seek_end: bool) -> None:
        self.close()
        fp = self.path.open("r", encoding=self.encoding, errors="replace")
        if seek_end:
            fp.seek(0, os.SEEK_END)
        stat_result = os.fstat(fp.fileno())
        self._fp = fp
        self._inode = stat_result.st_ino
        self._offset = fp.tell()
        self._buffer = ""

    def poll_lines(self) -> list[str]:
        """Return newly appended complete lines since the last poll."""
        try:
            stat_result = os.stat(self.path)
        except FileNotFoundError:
            if self._fp is not None:
                logger.info("日志文件已被移走或轮转，等待新文件生成: %s", self.path)
                self.close()
            elif not self._missing_logged:
                logger.warning("等待日志文件出现: %s", self.path)
                self._missing_logged = True
            return []
        except OSError as exc:
            logger.debug("访问日志文件状态失败（可能是正在轮转）: %s", exc)
            return []

        if self._fp is None:
            try:
                logger.info("检测到日志文件，开始监听: %s", self.path)
                self._open_file(seek_end=False)
                self._missing_logged = False
            except OSError as exc:
                logger.debug("打开日志文件失败，将在下次轮询重试: %s", exc)
                return []
        else:
            rotated = (
                self._inode is not None
                and stat_result.st_ino != 0
                and stat_result.st_ino != self._inode
            )
            truncated = stat_result.st_size < self._offset
            if rotated or truncated:
                reason = "轮转（inode 变化）" if rotated else "被清空/截断"
                logger.info("检测到日志文件%s，重新从开头读取: %s", reason, self.path)
                try:
                    self._open_file(seek_end=False)
                except OSError as exc:
                    logger.debug("重新打开日志文件失败，稍后重试: %s", exc)
                    return []

        assert self._fp is not None
        try:
            chunk = self._fp.read()
            self._offset = self._fp.tell()
        except OSError as exc:
            logger.warning("读取日志文件出错，将在下次轮询重新打开: %s", exc)
            self.close()
            return []

        if not chunk:
            return []

        self._buffer += chunk
        lines: list[str] = []
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            lines.append(line.rstrip("\r"))
        return lines

    def close(self) -> None:
        if self._fp is not None:
            try:
                self._fp.close()
            except OSError:
                pass
        self._fp = None
        self._inode = None
        self._offset = 0
        self._buffer = ""
