"""设备探测工具：列出蓝牙电量节点与 2.4G HID 接收器接口，方便适配新设备。

用法: python tools/probe_devices.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from battery_tray.bluetooth import clean_name, read_bluetooth_devices
from battery_tray.hid_devices import list_receivers

try:
    import hid
except ImportError:
    hid = None


def main() -> None:
    print("=== 蓝牙设备（系统电量属性） ===")
    bt = read_bluetooth_devices()
    for d in bt:
        print(f"  {d.name}  {d.level_text}")
    if not bt:
        print("  (无)")

    print("\n=== 2.4G / 无线 HID 接收器 ===")
    for r in list_receivers():
        print(f"  {r.name}  {r.id_text}  vendor={r.vendor}  interfaces={r.interfaces}")

    if hid:
        print("\n=== HID 接口详情（usage_page 非标准） ===")
        for d in hid.enumerate():
            if d["usage_page"] >= 0xFF00:
                print(f"  VID={d['vendor_id']:04X} PID={d['product_id']:04X} "
                      f"IF={d['interface_number']} UP={d['usage_page']:04X} "
                      f"U={d['usage']:04X} product={d['product_string']!r}")


if __name__ == "__main__":
    main()
