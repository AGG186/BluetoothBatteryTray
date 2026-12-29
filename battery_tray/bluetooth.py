"""通过 Windows SetupAPI 读取已连接蓝牙设备的电量。

Windows 10/11 会把蓝牙设备（BLE GATT Battery Service 0x180F/0x2A19
与经典蓝牙 HFP 耳机）的电量写入 PnP 设备属性：
    DEVPKEY_Bluetooth_BatteryLevel = {104EA319-6EE2-4701-BD47-8DDBF425BBE5}, 2
这正是「设置 → 蓝牙和其他设备」里显示百分比的数据来源，只读、不向设备发包。

断开后 Windows 会保留设备节点与最后一次电量，因此还要用
DEVPKEY_DeviceContainer_IsConnected 排除未连接的旧缓存。
"""

from __future__ import annotations

import ctypes
import struct
import uuid
from ctypes import wintypes

from . import DeviceReading

setupapi = ctypes.WinDLL("setupapi.dll", use_last_error=True)

DIGCF_PRESENT = 0x00000002
DIGCF_ALLCLASSES = 0x00000004
SPDRP_DEVICEDESC = 0x00000000
SPDRP_FRIENDLYNAME = 0x0000000C
DEVPROP_TYPE_BYTE = 0x00000003
DEVPROP_TYPE_UINT16 = 0x00000006
DEVPROP_TYPE_UINT32 = 0x00000007


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> "GUID":
        return cls.from_buffer_copy(uuid.UUID(text.strip("{}")).bytes_le)


class DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.ULONG)]


class SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("ClassGuid", GUID),
        ("DevInst", wintypes.DWORD),
        ("Reserved", ctypes.c_void_p),
    ]


setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD
]
setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
setupapi.SetupDiEnumDeviceInfo.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(SP_DEVINFO_DATA)
]
setupapi.SetupDiEnumDeviceInfo.restype = wintypes.BOOL
setupapi.SetupDiGetDevicePropertyW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(SP_DEVINFO_DATA), ctypes.POINTER(DEVPROPKEY),
    ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), wintypes.DWORD,
]
setupapi.SetupDiGetDevicePropertyW.restype = wintypes.BOOL
setupapi.SetupDiGetDeviceRegistryPropertyW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(SP_DEVINFO_DATA), wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
setupapi.SetupDiGetDeviceRegistryPropertyW.restype = wintypes.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

BATTERY_PROPKEY = DEVPROPKEY(
    GUID.from_str("{104EA319-6EE2-4701-BD47-8DDBF425BBE5}"), 2
)
# DEVPKEY_DeviceContainer_IsConnected：整台设备当前是否真的连着。
# 断开蓝牙后 Windows 会保留 PnP 节点和最后一次电量，必须靠这个键排除旧缓存。
CONNECTED_PROPKEY = DEVPROPKEY(
    GUID.from_str("{83DA6326-97A6-4088-9453-A1923F573B29}"), 15
)

# 同一物理蓝牙设备会枚举出多个功能节点（音频、AVRCP、HFP 等），
# 这些后缀不是设备本名，去掉后便于展示与去重。
SUFFIXES = (
    " Hands-Free AG",
    " Hands-Free",
    " Avrcp 传输",
    " AVRCP",
    " Stereo",
    " Monitor",
)


def _device_name(hdev: wintypes.HANDLE, devinfo: SP_DEVINFO_DATA) -> str:
    buf = ctypes.create_string_buffer(1024)
    needed = wintypes.DWORD()
    for key in (SPDRP_FRIENDLYNAME, SPDRP_DEVICEDESC):
        if setupapi.SetupDiGetDeviceRegistryPropertyW(
            hdev, ctypes.byref(devinfo), key, None, buf, len(buf), ctypes.byref(needed)
        ):
            text = buf.raw[: needed.value].decode("utf-16-le", errors="ignore").strip("\x00 ")
            if text:
                return text
    return "未知蓝牙设备"


def _battery_level(hdev: wintypes.HANDLE, devinfo: SP_DEVINFO_DATA) -> int | None:
    buf = ctypes.create_string_buffer(64)
    ptype = wintypes.ULONG()
    needed = wintypes.DWORD()
    ok = setupapi.SetupDiGetDevicePropertyW(
        hdev, ctypes.byref(devinfo), ctypes.byref(BATTERY_PROPKEY),
        ctypes.byref(ptype), buf, len(buf), ctypes.byref(needed), 0,
    )
    if not ok:
        return None
    data = buf.raw[: needed.value]
    try:
        if ptype.value == DEVPROP_TYPE_BYTE and len(data) >= 1:
            value = data[0]
        elif ptype.value == DEVPROP_TYPE_UINT16 and len(data) >= 2:
            value = struct.unpack_from("<H", data)[0]
        elif ptype.value == DEVPROP_TYPE_UINT32 and len(data) >= 4:
            value = struct.unpack_from("<I", data)[0]
        else:
            return None
    except struct.error:
        return None
    return value if 0 <= value <= 100 else None


def _is_connected(hdev: wintypes.HANDLE, devinfo: SP_DEVINFO_DATA) -> bool | None:
    """返回设备容器连接状态；系统不提供该属性时返回 None。"""
    buf = ctypes.create_string_buffer(16)
    ptype = wintypes.ULONG()
    needed = wintypes.DWORD()
    ok = setupapi.SetupDiGetDevicePropertyW(
        hdev, ctypes.byref(devinfo), ctypes.byref(CONNECTED_PROPKEY),
        ctypes.byref(ptype), buf, len(buf), ctypes.byref(needed), 0,
    )
    if not ok or needed.value < 1:
        return None
    return bool(buf.raw[0])


def clean_name(name: str) -> str:
    for suffix in SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)].strip()
    return name


def read_bluetooth_devices() -> list[DeviceReading]:
    """枚举当前在线且带电量属性的蓝牙设备。"""
    hdev = setupapi.SetupDiGetClassDevsW(
        None, None, None, DIGCF_PRESENT | DIGCF_ALLCLASSES
    )
    if hdev == wintypes.HANDLE(-1).value or not hdev:
        raise ctypes.WinError(ctypes.get_last_error())

    found: dict[str, DeviceReading] = {}
    try:
        index = 0
        while True:
            devinfo = SP_DEVINFO_DATA()
            devinfo.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
            if not setupapi.SetupDiEnumDeviceInfo(hdev, index, ctypes.byref(devinfo)):
                break
            index += 1
            if _is_connected(hdev, devinfo) is False:
                continue
            level = _battery_level(hdev, devinfo)
            if level is None:
                continue
            name = clean_name(_device_name(hdev, devinfo))
            # 优先保留电量更低的读数（例如左右耳分别上报时）
            if name not in found or level < (found[name].level or 101):
                found[name] = DeviceReading(name=name, level=level, source="蓝牙")
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)

    return sorted(found.values(), key=lambda d: d.name)
