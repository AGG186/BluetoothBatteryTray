"""读取 ATK A87 Pro 2.4G 接收器电量（厂商私有 HID 协议）。

Windows 的标准蓝牙电量属性不覆盖 USB 2.4G 接收器，
因此这里直接向 ATK 接收器的 vendor HID 通道发送只读查询。

协议（据 X-Battery / BatteryHub 公开资料并在本机实测）：
  - VID: 0x373B, Usage Page: 0xFF60, Usage: 0x0061
  - 查询帧(33 字节，首字节为 Report 0 占位): 00 02 96 24 + 29 个 0
  - 响应帧: 以 02 96 24 开头，byte3 = 电量百分比(1-100)，byte4 非 0 = 充电中
"""

from __future__ import annotations

import time

try:
    import hid
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("请先安装 hidapi: pip install hidapi") from exc

from . import DeviceReading

ATK_VID = 0x373B
BATTERY_USAGE_PAGE = 0xFF60
BATTERY_USAGE = 0x0061
QUERY_PACKET = bytes([0x00, 0x02, 0x96, 0x24]) + bytes(29)
RESPONSE_PREFIX = bytes([0x02, 0x96, 0x24])
# 只放开已核验的型号，避免误向其他 ATK 设备发命令
SUPPORTED_PIDS = {0x1152, 0x111F}


def read_atk_devices() -> list[DeviceReading]:
    """返回已连接且响应电量查询的 ATK 无线键盘。"""
    results: list[DeviceReading] = []
    for desc in hid.enumerate(ATK_VID, 0):
        if desc["product_id"] not in SUPPORTED_PIDS:
            continue
        if desc["usage_page"] != BATTERY_USAGE_PAGE or desc["usage"] != BATTERY_USAGE:
            continue
        raw = b""
        for _attempt in range(4):
            device = hid.device()
            try:
                device.open_path(desc["path"])
                device.set_nonblocking(1)
                device.write(list(QUERY_PACKET))
                time.sleep(0.3)
                raw = bytes(device.read(33))
                if raw[:1] == b"\x00" and len(raw) >= 5:
                    break
            except OSError:
                time.sleep(0.15)
            finally:
                device.close()

        body = raw[1:] if raw[:1] == b"\x00" else raw
        if not body.startswith(RESPONSE_PREFIX) or len(body) < 5:
            continue
        level = body[3]
        if not 1 <= level <= 100:
            continue
        results.append(
            DeviceReading(
                name=desc["product_string"] or "ATK A87 Pro",
                level=level,
                charging=body[4] != 0,
                source="2.4G",
            )
        )
    return results
