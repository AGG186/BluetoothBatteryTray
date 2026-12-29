"""入口：定时采集蓝牙与 2.4G 设备电量，并显示在托盘 / 任务栏。"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import time

import pystray

from . import __version__
from .collector import collect_devices
from .taskbar_bar import TaskbarBar
from .tray import build_menu, make_icon, make_tooltip

log = logging.getLogger("battery_tray")


def print_once() -> None:
    devices = collect_devices()
    if not devices:
        print("未发现可读取电量的蓝牙或 2.4G 设备。")
        return
    print(f"{'设备':<34} {'连接方式':<8} {'电量':>6}  备注")
    print("-" * 72)
    for d in devices:
        print(f"{d.name:<34} {d.source:<8} {d.level_text:>6}  {d.detail}")


def run_tray(interval: int, show_bar: bool) -> None:
    bar = TaskbarBar()
    if show_bar:
        bar.start()
    else:
        bar.hide()

    current: list = []
    icon = pystray.Icon("bt_battery_tray", make_icon([]), "正在读取设备…")

    def refresh() -> None:
        nonlocal current
        current = collect_devices()
        icon.icon = make_icon(current)
        icon.title = make_tooltip(current)
        icon.menu = build_menu(current, callbacks)
        bar.update(current)
        log.debug("刷新完成: %s", [d.menu_text() for d in current])

    def on_refresh() -> None:
        threading.Thread(target=refresh, daemon=True).start()

    def on_toggle_bar(icon_obj, item) -> None:
        if bar.is_visible:
            bar.hide()
        else:
            bar.show()
            bar.update(current)

    def on_exit(icon_obj, item) -> None:
        bar.stop()
        icon_obj.stop()

    callbacks = {
        "refresh": on_refresh,
        "toggle_bar": on_toggle_bar,
        "bar_visible": lambda _item: bar.is_visible,
        "exit": on_exit,
    }

    icon.menu = build_menu([], callbacks)

    def worker() -> None:
        while True:
            try:
                refresh()
            except Exception:
                log.exception("刷新异常")
            time.sleep(interval)

    threading.Thread(target=worker, daemon=True).start()
    icon.run()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="蓝牙 & 2.4G 设备电量任务栏显示")
    parser.add_argument("--once", action="store_true", help="只读取一次并打印结果")
    parser.add_argument("--interval", type=int, default=30, help="刷新间隔（秒，默认 30）")
    parser.add_argument("--no-bar", action="store_true", help="启动时不显示任务栏电量条")
    parser.add_argument("--verbose", action="store_true", help="输出调试日志")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if args.once:
        print_once()
        return 0
    if sys.platform != "win32":
        print("该程序仅支持 Windows。", file=sys.stderr)
        return 1
    run_tray(interval=max(5, args.interval), show_bar=not args.no_bar)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
