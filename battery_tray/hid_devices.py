"""通用 2.4G 无线接收器识别。

通过 HID 接口枚举本机已连接的无线接收器，按 VID:PID 去重，
并将已知协议分发给对应的电量解析器（见 atk_hid.py）。
"""

from __future__ import annotations

from dataclasses import dataclass

try:
    import hid
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("请先安装 hidapi: pip install hidapi") from exc

from . import DeviceReading
from . import atk_hid, mchose_hid

# 常见无线外设厂商 VID（用于无明确 Dongle 字样时辅助识别）
WIRELESS_VIDS = {
    0x373B: "ATK / VXE",
    0x3554: "ATK / VXE / VGN",
    0x3837: "MCHOSE 迈从",
    0x5253: "MCHOSE 迈从",
    0x046D: "Logitech 罗技",
    0x1532: "Razer 雷蛇",
    0x0C45: "AULA 狼蛛",
    0x25A7: "2.4G 无线接收器",
}

RECEIVER_KEYWORDS = ("receiver", "dongle", "2.4g", "接收器", "wireless")


@dataclass(frozen=True)
class Receiver:
    name: str
    vid: int
    pid: int
    vendor: str
    interfaces: int = 0

    @property
    def id_text(self) -> str:
        return f"{self.vid:04X}:{self.pid:04X}"


def list_receivers() -> list[Receiver]:
    """枚举当前连接的 2.4G / 无线 HID 接收器。"""
    grouped: dict[tuple[int, int], Receiver] = {}
    for desc in hid.enumerate():
        vid, pid = desc["vendor_id"], desc["product_id"]
        name = (desc["product_string"] or "").strip()
        low = name.lower()
        vendor = WIRELESS_VIDS.get(vid, "")
        is_receiver = any(k in low for k in RECEIVER_KEYWORDS) or bool(vendor)
        if not is_receiver:
            continue
        # 跳过纯系统 HID Collection（无产品名且非已知无线厂商）
        if not name and not vendor:
            continue
        key = (vid, pid)
        if key in grouped:
            prev = grouped[key]
            grouped[key] = Receiver(
                name=prev.name or name,
                vid=vid,
                pid=pid,
                vendor=vendor or prev.vendor,
                interfaces=prev.interfaces + 1,
            )
        else:
            grouped[key] = Receiver(
                name=name or vendor or "未知 2.4G 接收器",
                vid=vid,
                pid=pid,
                vendor=vendor,
                interfaces=1,
            )
    return sorted(grouped.values(), key=lambda r: r.name)


def read_2_4g_devices() -> list[DeviceReading]:
    """读取支持协议的 2.4G 设备电量，并列出尚未适配协议的接收器。"""
    devices: list[DeviceReading] = []
    supported_vid_pids: set[tuple[int, int]] = set()

    # 已实测的协议解析器
    atk_readings = atk_hid.read_atk_devices()
    devices.extend(atk_readings)
    supported_vid_pids.update((atk_hid.ATK_VID, pid) for pid in atk_hid.SUPPORTED_PIDS)

    mchose_readings = mchose_hid.read_mchose_devices()
    devices.extend(mchose_readings)
    supported_vid_pids.update(
        (mchose_hid.MCHOSE_VID, pid) for pid in mchose_hid.SUPPORTED_PIDS
    )

    for receiver in list_receivers():
        if (receiver.vid, receiver.pid) in supported_vid_pids:
            continue
        devices.append(
            DeviceReading(
                name=receiver.name,
                level=None,
                source="2.4G",
                detail=f"{receiver.id_text} · 待适配电量协议",
            )
        )
    return devices
