"""读取 MCHOSE A7 V3 Pro 2.4G 接收器电量（厂商私有 HID 协议）。

Windows 的标准蓝牙电量属性不覆盖 USB 2.4G 接收器，
因此这里向迈从接收器的 vendor HID 通道发送只读状态查询。

协议（据公开迈从接收器协议资料并在本机 3837:1018 实测）：
  - VID: 0x3837, PID: 0x1018, 产品名: MCHOSE A7 V3 Pro
  - 通道: FF01:0001（MI_02 Col02），64 字节 Report 4D
  - 查询帧: 4D 01 01 00 00 09 00 00 08 + 55 个 0
  - 响应帧: 4D 01 01 10 00 09 ...，byte 19 = 充电值，byte 20 = 电量百分比(1-100)
"""

from __future__ import annotations

import time

try:
    import hid
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("请先安装 hidapi: pip install hidapi") from exc

from . import DeviceReading

MCHOSE_VID = 0x3837
SUPPORTED_PIDS = {0x1018}
BATTERY_USAGE_PAGE = 0xFF01
BATTERY_USAGE = 0x0001
EXACT_PRODUCT = "MCHOSE A7 V3 Pro"

REPORT_LEN = 64
STATUS_REQUEST = bytes([0x4D, 0x01, 0x01, 0x00, 0x00, 0x09, 0x00, 0x00, 0x08]) + bytes(55)
RESPONSE_PREFIX = bytes([0x4D, 0x01, 0x01, 0x10, 0x00, 0x09])
LEVEL_INDEX = 20
CHARGING_INDEX = 19


def read_mchose_devices() -> list[DeviceReading]:
    """返回已连接且响应只读状态查询的迈从无线鼠标。"""
    results: list[DeviceReading] = []
    for desc in hid.enumerate(MCHOSE_VID, 0):
        if desc["product_id"] not in SUPPORTED_PIDS:
            continue
        if (desc["product_string"] or "").strip() != EXACT_PRODUCT:
            continue
        if desc["usage_page"] != BATTERY_USAGE_PAGE or desc["usage"] != BATTERY_USAGE:
            continue

        device = hid.device()
        try:
            device.open_path(desc["path"])
            device.set_nonblocking(1)
            previous = b""
            for _attempt in range(4):
                device.write(list(STATUS_REQUEST))
                time.sleep(0.2)
                try:
                    raw = bytes(device.read(REPORT_LEN))
                except OSError:
                    continue
                if len(raw) <= LEVEL_INDEX or not raw.startswith(RESPONSE_PREFIX):
                    continue
                # 连续两份一致的状态帧再采信，避免偶发脏数据
                if raw != previous:
                    previous = raw
                    continue
                level = raw[LEVEL_INDEX]
                if 1 <= level <= 100:
                    results.append(
                        DeviceReading(
                            name=desc["product_string"] or EXACT_PRODUCT,
                            level=level,
                            charging=raw[CHARGING_INDEX] != 0,
                            source="2.4G",
                        )
                    )
                    break
        except OSError:
            continue
        finally:
            device.close()
    return results
