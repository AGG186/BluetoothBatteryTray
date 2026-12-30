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


def run_tray(interval: int, show_bar: bool, low_battery_threshold: int) -> None:
    bar = TaskbarBar()
    if show_bar:
        bar.start()
    else:
        bar.hide()

    current: list = []
    alerted_devices: set[tuple[str, str]] = set()
    icon = pystray.Icon("bt_battery_tray", make_icon([]), "正在读取设备…")

    def refresh() -> None:
        nonlocal current
        current = collect_devices()
        if low_battery_threshold > 0:
            for device in current:
                if device.level is None:
                    continue
                key = (device.source, device.name)
                if device.level <= low_battery_threshold:
                    if key not in alerted_devices:
                        icon.notify(
                            f"{device.name} 电量仅剩 {device.level}%",
                            "设备电量偏低",
                        )
                        alerted_devices.add(key)
                elif device.level >= min(100, low_battery_threshold + 5):
                    alerted_devices.discard(key)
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
        while not icon.visible:
            time.sleep(0.1)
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
    parser.add_argument("--low-battery", type=int, default=20,
                        help="低电量提醒阈值（百分比，默认 20；设为 0 关闭）")
    parser.add_argument("--verbose", action="store_true", help="输出调试日志")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if not 0 <= args.low_battery <= 100:
        parser.error("--low-battery 必须在 0 到 100 之间")
    if args.once:
        print_once()
        return 0
    if sys.platform != "win32":
        print("该程序仅支持 Windows。", file=sys.stderr)
        return 1
    run_tray(interval=max(5, args.interval), show_bar=not args.no_bar,
             low_battery_threshold=args.low_battery)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
