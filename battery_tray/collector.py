"""统一采集蓝牙与 2.4G 无线设备电量。"""

from __future__ import annotations

import logging

from . import DeviceReading
from .bluetooth import read_bluetooth_devices
from .hid_devices import read_2_4g_devices

log = logging.getLogger(__name__)


def collect_devices() -> list[DeviceReading]:
    """返回所有已识别设备；采集失败时尽量保留其他来源的结果。"""
    devices: list[DeviceReading] = []
    try:
        devices.extend(read_bluetooth_devices())
    except Exception:
        log.exception("读取蓝牙设备电量失败")
    try:
        devices.extend(read_2_4g_devices())
    except Exception:
        log.exception("读取 2.4G 接收器失败")
    return sorted(devices, key=lambda d: (d.level is None, d.name))
