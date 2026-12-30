"""Unit tests for Minecraft log line parser."""

import unittest

from mc_notifier.parser import EventType, parse_log_line


class ParserTests(unittest.TestCase):
    def test_vanilla_and_fabric_join_leave(self) -> None:
        ev = parse_log_line("[12:34:56] [Server thread/INFO]: Steve joined the game")
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.event_type, EventType.PLAYER_JOIN)
        self.assertEqual(ev.player, "Steve")

        ev_leave = parse_log_line("[12:40:00] [Server thread/INFO]: Steve left the game")
        self.assertIsNotNone(ev_leave)
        assert ev_leave is not None
        self.assertEqual(ev_leave.event_type, EventType.PLAYER_LEAVE)
        self.assertEqual(ev_leave.player, "Steve")

    def test_forge_and_neoforge_join(self) -> None:
        lines = [
            "[30Dec2026 12:34:56.789] [Server thread/INFO] [net.minecraft.server.MinecraftServer/]: Alex_99 joined the game",
            "[30Dec2026 12:34:56.789] [Server thread/INFO] [minecraft/DedicatedServer]: Alex_99 joined the game",
            "[12:34:56] [Server thread/INFO] (MinecraftServer) Alex_99 joined the game",
            "[12:34:56 INFO]: Alex_99 joined the game",
        ]
        for line in lines:
            with self.subTest(line=line):
                ev = parse_log_line(line)
                self.assertIsNotNone(ev)
                assert ev is not None
                self.assertEqual(ev.event_type, EventType.PLAYER_JOIN)
                self.assertEqual(ev.player, "Alex_99")

    def test_renamed_and_unicode_and_bedrock_players(self) -> None:
        ev_renamed = parse_log_line(
            "[12:34:56] [Server thread/INFO]: NewName (formerly known as OldName) joined the game"
        )
        self.assertIsNotNone(ev_renamed)
        assert ev_renamed is not None
        self.assertEqual(ev_renamed.player, "NewName")

        ev_cn = parse_log_line("[12:34:56] [Server thread/INFO]: 小明 joined the game")
        self.assertIsNotNone(ev_cn)
        assert ev_cn is not None
        self.assertEqual(ev_cn.player, "小明")

        ev_geyser = parse_log_line("[12:34:56] [Server thread/INFO]: .BedrockUser joined the game")
        self.assertIsNotNone(ev_geyser)
        assert ev_geyser is not None
        self.assertEqual(ev_geyser.player, ".BedrockUser")

    def test_ansi_codes_are_stripped(self) -> None:
        line = "\x1b[32m[12:34:56] [Server thread/INFO]: \x1b[0mSteve joined the game\x1b[m"
        ev = parse_log_line(line)
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.event_type, EventType.PLAYER_JOIN)
        self.assertEqual(ev.player, "Steve")

    def test_chat_spoofing_is_ignored(self) -> None:
        spoofed_lines = [
            "[12:34:56] [Server thread/INFO]: <Alex> Steve joined the game",
            "[12:34:56] [Server thread/INFO]: [Not Secure] <Alex> Steve joined the game",
            "[12:34:56] [Async Chat Thread - #0/INFO]: Steve joined the game",
            "[12:34:56] [Server thread/INFO]: * Steve joined the game",
            "[12:34:56] [Server thread/INFO]: Alex: Steve joined the game",
            "[12:34:56] [Server thread/INFO]: [Global] <Alex> Steve joined the game",
        ]
        for line in spoofed_lines:
            with self.subTest(line=line):
                self.assertIsNone(parse_log_line(line))

    def test_server_lifecycle_events(self) -> None:
        self.assertEqual(
            parse_log_line("[12:00:00] [Server thread/INFO]: Starting minecraft server version 1.21.1").event_type,  # type: ignore[union-attr]
            EventType.SERVER_STARTING,
        )
        self.assertEqual(
            parse_log_line('[12:00:15] [Server thread/INFO]: Done (14.253s)! For help, type "help"').event_type,  # type: ignore[union-attr]
            EventType.SERVER_STARTED,
        )
        self.assertEqual(
            parse_log_line("[12:59:00] [Server thread/INFO]: Stopping the server").event_type,  # type: ignore[union-attr]
            EventType.SERVER_STOPPING,
        )


if __name__ == "__main__":
    unittest.main()
