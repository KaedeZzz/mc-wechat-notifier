"""Unit tests for LogTailer (append, partial lines, rotation, truncation, delayed creation)."""

import tempfile
import unittest
from pathlib import Path

from mc_notifier.tailer import LogTailer


class TailerTests(unittest.TestCase):
    def test_tail_append_and_partial_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "latest.log"
            log_file.write_text("old line\n", encoding="utf-8")

            reconstructed: list[str] = []
            tailer = LogTailer(log_file)
            tailer.start(reconstruct_callback=reconstructed.extend)
            self.assertEqual(reconstructed, ["old line"])
            self.assertEqual(tailer.poll_lines(), [])

            with log_file.open("a", encoding="utf-8") as fp:
                fp.write("partial ")
            self.assertEqual(tailer.poll_lines(), [])

            with log_file.open("a", encoding="utf-8") as fp:
                fp.write("completed\nsecond line\r\n")
            self.assertEqual(tailer.poll_lines(), ["partial completed", "second line"])
            tailer.close()

    def test_log_rotation_by_rename(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "latest.log"
            rotated = Path(tmpdir) / "2026-12-30-1.log"
            log_file.write_text("before rotation\n", encoding="utf-8")

            tailer = LogTailer(log_file)
            tailer.start()
            self.assertEqual(tailer.poll_lines(), [])

            log_file.rename(rotated)
            log_file.write_text("after rotation 1\nafter rotation 2\n", encoding="utf-8")

            self.assertEqual(
                tailer.poll_lines(), ["after rotation 1", "after rotation 2"]
            )
            tailer.close()

    def test_log_truncation_in_place(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "latest.log"
            log_file.write_text("a" * 200 + "\n", encoding="utf-8")

            tailer = LogTailer(log_file)
            tailer.start()
            self.assertEqual(tailer.poll_lines(), [])

            log_file.write_text("short new line\n", encoding="utf-8")
            self.assertEqual(tailer.poll_lines(), ["short new line"])
            tailer.close()

    def test_delayed_file_creation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_file = Path(tmpdir) / "logs" / "latest.log"
            tailer = LogTailer(log_file)
            tailer.start()
            self.assertEqual(tailer.poll_lines(), [])

            log_file.parent.mkdir(parents=True, exist_ok=True)
            log_file.write_text("first line after creation\n", encoding="utf-8")
            self.assertEqual(tailer.poll_lines(), ["first line after creation"])
            tailer.close()


if __name__ == "__main__":
    unittest.main()
