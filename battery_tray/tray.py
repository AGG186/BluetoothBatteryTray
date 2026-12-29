"""系统托盘图标与菜单。"""

from __future__ import annotations

import pystray
from PIL import Image, ImageDraw, ImageFont

from . import DeviceReading
from .taskbar_bar import level_color

COLORS = {
    "#ef4444": (239, 68, 68),
    "#f59e0b": (245, 158, 11),
    "#22c55e": (34, 197, 94),
    "#94a3b8": (148, 163, 184),
}


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in ("C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_icon(devices: list[DeviceReading]) -> Image.Image:
    """用最低电量设备的百分比绘制托盘电池图标。"""
    known = [d.level for d in devices if d.level is not None]
    level = min(known) if known else None
    hex_color = level_color(level)
    color = COLORS[hex_color]

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((4, 15, 52, 49), radius=6, outline=color, width=4)
    draw.rounded_rectangle((54, 25, 60, 39), radius=2, fill=color)
    if level is not None:
        fill_w = max(0, int(40 * level / 100))
        if fill_w:
            draw.rounded_rectangle((9, 20, 9 + fill_w, 44), radius=3, fill=color)
    text = str(level) if level is not None else "?"
    font = _font(24)
    box = draw.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    text_color = (13, 17, 23, 255) if level is not None else color
    draw.text(((28 - tw) / 2, (32 - th) / 2 - 3), text, font=font, fill=text_color)
    return img


def make_tooltip(devices: list[DeviceReading]) -> str:
    lines = ["蓝牙 & 2.4G 设备电量"]
    if not devices:
        lines.append("未发现设备")
    else:
        for d in devices:
            lines.append(d.menu_text())
    return "\n".join(lines)


def build_menu(devices: list[DeviceReading], callbacks: dict) -> pystray.Menu:
    items = [pystray.MenuItem("蓝牙 & 2.4G 设备电量", lambda: None, enabled=False)]
    if devices:
        for d in devices:
            items.append(pystray.MenuItem(d.menu_text(), lambda: None, enabled=False))
    else:
        items.append(pystray.MenuItem("未发现设备", lambda: None, enabled=False))
    items.extend([
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("立即刷新", callbacks["refresh"]),
        pystray.MenuItem("显示任务栏电量条", callbacks["toggle_bar"],
                         checked=callbacks["bar_visible"]),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出", callbacks["exit"]),
    ])
    return pystray.Menu(*items)
