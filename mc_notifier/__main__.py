"""CLI entry point for mc_notifier."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__
from .app import MinecraftMonitorApp
from .config import load_config, write_default_config


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mc_notifier",
        description="监听 Minecraft 服务端日志，玩家上线时自动发送通知到企业微信/微信群。",
    )
    parser.add_argument(
        "-c",
        "--config",
        default="config.json",
        help="配置文件路径（默认: config.json）",
    )
    parser.add_argument(
        "--init-config",
        metavar="PATH",
        help="生成一份示例配置文件到指定路径并退出",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="配合 --init-config 使用，允许覆盖已有配置文件",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="发送一条配置测试消息并退出（用于验证 Webhook 是否可用）",
    )
    parser.add_argument(
        "--simulate-join",
        metavar="PLAYER",
        help="模拟指定玩家上线并立即发送通知，用于预览消息样式",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="输出调试日志",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if args.init_config:
        try:
            target = write_default_config(Path(args.init_config), overwrite=args.force)
            print(f"已生成配置文件: {target}")
            print("请编辑其中的 log_path 和 webhook_url 后，运行 --test 测试推送。")
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"生成配置文件失败: {exc}", file=sys.stderr)
            return 1

    try:
        config = load_config(args.config)
        app = MinecraftMonitorApp(config)
    except Exception as exc:  # noqa: BLE001
        print(f"配置错误: {exc}", file=sys.stderr)
        return 1

    if args.test:
        try:
            app.send_test_notification()
            print("测试通知发送成功！请检查微信/企业微信群消息。")
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"测试通知发送失败: {exc}", file=sys.stderr)
            return 1

    if args.simulate_join:
        try:
            app.simulate_player_join(args.simulate_join)
            print(f"已发送模拟上线通知（玩家: {args.simulate_join}）。")
            return 0
        except Exception as exc:  # noqa: BLE001
            print(f"发送模拟通知失败: {exc}", file=sys.stderr)
            return 1

    app.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
