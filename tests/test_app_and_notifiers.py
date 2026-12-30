"""Integration and unit tests for notifiers and MinecraftMonitorApp."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from mc_notifier.app import MinecraftMonitorApp
from mc_notifier.config import AppConfig, RetryConfig, load_config, write_default_config
from mc_notifier.notifiers import (
    NotificationDispatcher,
    NotificationError,
    NotificationMessage,
    WeComNotifier,
)


class _RecordingWebhookServer:
    def __init__(self, responses: list[tuple[int, dict[str, Any]]] | None = None) -> None:
        self.received: list[dict[str, Any]] = []
        self._responses = list(responses or [])
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8")
                parent.received.append(json.loads(raw))
                if parent._responses:
                    code, body = parent._responses.pop(0)
                else:
                    code, body = 200, {"errcode": 0, "errmsg": "ok"}
                data = json.dumps(body).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/webhook"

    def __enter__(self) -> _RecordingWebhookServer:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.server.shutdown()
        self.server.server_close()


class AppAndNotifierTests(unittest.TestCase):
    def test_wecom_markdown_and_text_mention_payloads(self) -> None:
        msg = NotificationMessage(title="T", markdown="**hi**", plain_text="hi")

        md_notifier = WeComNotifier(webhook_url="https://example.invalid/hook")
        self.assertEqual(
            md_notifier.build_payload(msg),
            {"msgtype": "markdown", "markdown": {"content": "**hi**"}},
        )

        mention_notifier = WeComNotifier(
            webhook_url="https://example.invalid/hook",
            msgtype="markdown",
            mention_all=True,
        )
        self.assertEqual(
            mention_notifier.build_payload(msg),
            {"msgtype": "text", "text": {"content": "hi", "mentioned_list": ["@all"]}},
        )

    def test_wecom_retries_on_transient_failure_and_raises_on_errcode(self) -> None:
        with _RecordingWebhookServer(
            responses=[
                (500, {"errcode": -1, "errmsg": "temporary"}),
                (200, {"errcode": 0, "errmsg": "ok"}),
            ]
        ) as mock_srv:
            notifier = WeComNotifier(webhook_url=mock_srv.url)
            dispatcher = NotificationDispatcher(
                [notifier], retry=RetryConfig(max_attempts=2, backoff_seconds=0.01)
            )
            dispatcher.send_sync(NotificationMessage("t", "md", "txt"))
            self.assertEqual(len(mock_srv.received), 2)

        with _RecordingWebhookServer(
            responses=[(200, {"errcode": 93000, "errmsg": "invalid webhook url"})]
        ) as mock_srv:
            notifier = WeComNotifier(webhook_url=mock_srv.url)
            with self.assertRaises(NotificationError):
                notifier.send(NotificationMessage("t", "md", "txt"))

    def test_cooldown_ignore_and_state_reconstruction(self) -> None:
        now_t = [100.0]

        class DummyDispatcher(NotificationDispatcher):
            def __init__(self) -> None:
                super().__init__([])
                self.sent: list[NotificationMessage] = []

            def enqueue(self, message: NotificationMessage) -> None:
                self.sent.append(message)

        dummy = DummyDispatcher()
        cfg = AppConfig(
            server_name="测试模组服",
            log_path=Path("/tmp/nonexistent.log"),
            notify_join=True,
            notify_leave=False,
            join_cooldown_seconds=30.0,
            ignore_players=[r"bot_.*"],
            notifiers=[],
        )
        app = MinecraftMonitorApp(
            cfg,
            dispatcher=dummy,
            clock=lambda: now_t[0],
            now_fn=lambda: datetime(2026, 12, 30, 20, 0, 0),
        )

        # Reconstruct prior state: Alice joined before restart, Bob joined after restart.
        app.reconstruct_online_players(
            [
                "[19:00:00] [Server thread/INFO]: Alice joined the game",
                "[19:10:00] [Server thread/INFO]: Starting minecraft server version 1.21.1",
                "[19:11:00] [Server thread/INFO]: Bob joined the game",
            ]
        )
        self.assertEqual(app.online_players, {"Bob"})

        # Ignored bot joins -> no notification and not added to online list.
        self.assertIsNone(
            app.process_line("[20:00:00] [Server thread/INFO]: bot_farm joined the game")
        )
        self.assertEqual(len(dummy.sent), 0)

        # Steve joins -> triggers notification showing Bob & Steve online.
        msg = app.process_line(
            "[30Dec2026 20:00:01.123] [Server thread/INFO] [net.minecraft.server.MinecraftServer/]: Steve joined the game"
        )
        self.assertIsNotNone(msg)
        self.assertEqual(len(dummy.sent), 1)
        self.assertIn("Steve", dummy.sent[0].markdown)
        self.assertIn("2 人（Bob、Steve）", dummy.sent[0].markdown)

        # Steve reconnects within 10s -> suppressed by 30s cooldown.
        now_t[0] = 110.0
        app.process_line("[20:00:05] [Server thread/INFO]: Steve left the game")
        self.assertIsNone(
            app.process_line("[20:00:10] [Server thread/INFO]: Steve joined the game")
        )
        self.assertEqual(len(dummy.sent), 1)

        # After cooldown expires -> notifies again.
        now_t[0] = 135.0
        self.assertIsNotNone(
            app.process_line("[20:00:35] [Server thread/INFO]: Steve joined the game")
        )
        self.assertEqual(len(dummy.sent), 2)

    def test_end_to_end_tail_to_webhook(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir, _RecordingWebhookServer() as mock_srv:
            log_file = Path(tmpdir) / "latest.log"
            log_file.write_text("", encoding="utf-8")

            cfg_file = Path(tmpdir) / "config.json"
            write_default_config(cfg_file)
            raw = json.loads(cfg_file.read_text(encoding="utf-8"))
            raw["log_path"] = str(log_file)
            raw["poll_interval_seconds"] = 0.05
            raw["notifiers"][0]["webhook_url"] = mock_srv.url
            cfg_file.write_text(json.dumps(raw), encoding="utf-8")

            cfg = load_config(cfg_file)
            app = MinecraftMonitorApp(cfg)
            runner = threading.Thread(target=app.run_forever, daemon=True)
            runner.start()

            try:
                time.sleep(0.15)
                with log_file.open("a", encoding="utf-8") as fp:
                    fp.write(
                        "[30Dec2026 21:00:00.000] [Server thread/INFO] [net.minecraft.server.MinecraftServer/]: Kaede joined the game\n"
                    )
                    fp.flush()

                deadline = time.monotonic() + 3.0
                while len(mock_srv.received) < 1 and time.monotonic() < deadline:
                    time.sleep(0.05)

                self.assertEqual(len(mock_srv.received), 1)
                self.assertEqual(mock_srv.received[0]["msgtype"], "markdown")
                self.assertIn("Kaede", mock_srv.received[0]["markdown"]["content"])
            finally:
                app.request_stop()
                runner.join(timeout=3.0)


if __name__ == "__main__":
    unittest.main()
