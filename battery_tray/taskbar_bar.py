"""任务栏上方的紧凑电量条（可选显示，Win32 原生实现，无 GUI 框架依赖）。

用 WS_EX_TOOLWINDOW + WS_EX_TOPMOST 的无边框窗口贴在任务栏上沿，
每行以「设备类型图标 + 电量」的形式展示，不显示完整设备名，点击窗口可隐藏。
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

import win32api
import win32con
import win32gui

_user32 = ctypes.windll.user32
_shell32 = ctypes.windll.shell32
ABM_GETTASKBARPOS = 0x00000005

# 启用 DPI 感知，让工作区坐标与任务栏坐标处于同一坐标系
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
except Exception:
    try:
        _user32.SetProcessDPIAware()
    except Exception:
        pass


class APPBARDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uCallbackMessage", wintypes.UINT),
        ("uEdge", wintypes.UINT),
        ("rc", wintypes.RECT),
        ("lParam", wintypes.LPARAM),
    ]


_shell32.SHAppBarMessage.argtypes = [wintypes.UINT, ctypes.POINTER(APPBARDATA)]
_shell32.SHAppBarMessage.restype = wintypes.UINT
_user32.DrawTextW.argtypes = [
    wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int,
    ctypes.POINTER(wintypes.RECT), wintypes.UINT,
]
_user32.DrawTextW.restype = ctypes.c_int

SPI_GETWORKAREA = 0x0030
WM_APP_UPDATE = win32con.WM_APP + 1

BG = "#000000"
BORDER = "#2b2b2b"
FONT_NAME = "Microsoft YaHei UI"
ICON_W = 20
CELL_H = 34
RADIUS = 10  # 圆角半径（像素）


def level_color(level: int | None) -> str:
    if level is None:
        return "#94a3b8"
    if level <= 20:
        return "#ef4444"
    if level <= 50:
        return "#f59e0b"
    return "#22c55e"


def _colorref(hex_color: str) -> int:
    """将 #RRGGBB 转成 Win32 COLORREF (0x00BBGGRR)。"""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def _draw_text(hdc: int, text: str, rect: tuple[int, int, int, int], flags: int) -> None:
    rc = wintypes.RECT(*rect)
    _user32.DrawTextW(hdc, text, len(text), ctypes.byref(rc), flags)


def _work_area() -> tuple[int, int, int, int]:
    return win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0)))["Work"]


def _taskbar_top() -> int | None:
    """获取任务栏上沿坐标，避免电量条覆盖系统托盘 / 时钟。"""
    abd = APPBARDATA()
    abd.cbSize = ctypes.sizeof(APPBARDATA)
    if _shell32.SHAppBarMessage(ABM_GETTASKBARPOS, ctypes.byref(abd)):
        return abd.rc.top
    return None


def _draw_icon(hdc: int, kind: str, x: int, color: int) -> None:
    """绘制简洁的设备类型线框图标（键盘 / 鼠标 / 耳机 / 通用）。"""
    pen = win32gui.CreatePen(win32con.PS_SOLID, 1, color)
    old_pen = win32gui.SelectObject(hdc, pen)
    old_brush = win32gui.SelectObject(hdc, win32gui.GetStockObject(win32con.NULL_BRUSH))
    try:
        if kind == "keyboard":
            win32gui.Rectangle(hdc, x, 11, x + 18, 23)
            for yy in (14, 17, 20):
                win32gui.MoveToEx(hdc, x + 3, yy)
                win32gui.LineTo(hdc, x + 15, yy)
        elif kind == "mouse":
            win32gui.Ellipse(hdc, x + 3, 9, x + 15, 25)
            win32gui.MoveToEx(hdc, x + 9, 11)
            win32gui.LineTo(hdc, x + 9, 16)
        elif kind == "headset":
            win32gui.Arc(hdc, x + 2, 10, x + 17, 22, x + 2, 16, x + 17, 16)
            win32gui.Rectangle(hdc, x + 1, 16, x + 5, 23)
            win32gui.Rectangle(hdc, x + 14, 16, x + 18, 23)
        else:
            win32gui.Rectangle(hdc, x + 1, 12, x + 15, 22)
            win32gui.Rectangle(hdc, x + 15, 15, x + 17, 19)
    finally:
        win32gui.SelectObject(hdc, old_brush)
        win32gui.SelectObject(hdc, old_pen)
        win32gui.DeleteObject(pen)


class TaskbarBar:
    """在独立线程中运行的任务栏小条。"""

    def __init__(self) -> None:
        self._devices: list = []
        self._visible = threading.Event()
        self._hwnd: int | None = None
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._region_key: tuple[int, int] | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            self.show()
            return
        self._visible.set()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5)

    def _post(self, msg: int) -> None:
        hwnd = self._hwnd
        if hwnd and win32gui.IsWindow(hwnd):
            try:
                win32gui.PostMessage(hwnd, msg, 0, 0)
            except Exception:
                pass

    def show(self) -> None:
        self._visible.set()
        self._post(WM_APP_UPDATE)

    def hide(self) -> None:
        self._visible.clear()
        self._post(WM_APP_UPDATE)

    @property
    def is_visible(self) -> bool:
        return self._visible.is_set()

    def update(self, devices: list) -> None:
        self._devices = list(devices)
        self._post(WM_APP_UPDATE)

    def stop(self) -> None:
        self._visible.clear()
        self._post(win32con.WM_CLOSE)

    def _items(self) -> list[tuple[str, str, str]]:
        if not self._devices:
            return [("device", "无设备", "#94a3b8")]
        return [
            (d.kind, d.level_text, level_color(d.level))
            for d in self._devices
        ]

    def _draw(self, hwnd: int) -> None:
        left, _top, right, bottom = _work_area()
        taskbar_top = _taskbar_top()
        height = CELL_H
        items = self._items()
        close_text = " × "

        dc = win32gui.GetDC(hwnd)
        lf = win32gui.LOGFONT()
        lf.lfHeight = 16
        lf.lfWeight = 400
        lf.lfQuality = win32con.CLEARTYPE_QUALITY
        lf.lfFaceName = FONT_NAME
        font = win32gui.CreateFontIndirect(lf)
        old_font = win32gui.SelectObject(dc, font)
        widths = [win32gui.GetTextExtentPoint32(dc, text)[0] for _, text, _ in items]
        close_w = win32gui.GetTextExtentPoint32(dc, close_text)[0]
        pad = 12
        gap = 8
        cell_ws = [ICON_W + gap + w for w in widths]
        total_w = sum(w + pad * 2 for w in cell_ws) + close_w + pad * 2 + 12

        if self.is_visible:
            x = max(left, right - total_w - 12)
            anchor = min(bottom, taskbar_top) if taskbar_top else bottom
            y = anchor - height - 4
            win32gui.SetWindowPos(
                hwnd, win32con.HWND_TOPMOST, x, y, total_w, height,
                win32con.SWP_SHOWWINDOW,
            )
            # 仅在尺寸变化时更新圆角窗口区域，避免 SetWindowRgn 触发重绘循环
            region_key = (total_w, height)
            if self._region_key != region_key:
                r = RADIUS * 2
                hrgn = win32gui.CreateRoundRectRgn(0, 0, total_w + 1, height + 1, r, r)
                win32gui.SetWindowRgn(hwnd, hrgn, True)
                self._region_key = region_key

            mem_dc = win32gui.CreateCompatibleDC(dc)
            bmp = win32gui.CreateCompatibleBitmap(dc, total_w, height)
            win32gui.SelectObject(mem_dc, bmp)
            win32gui.SelectObject(mem_dc, font)
            win32gui.SetBkMode(mem_dc, win32con.TRANSPARENT)

            br_bg = win32gui.CreateSolidBrush(_colorref(BG))
            br_border = win32gui.CreatePen(win32con.PS_SOLID, 1, _colorref(BORDER))
            old_brush = win32gui.SelectObject(mem_dc, br_bg)
            win32gui.SelectObject(mem_dc, br_border)
            win32gui.RoundRect(mem_dc, 0, 0, total_w, height, RADIUS * 2, RADIUS * 2)

            cx = pad
            flags = win32con.DT_SINGLELINE | win32con.DT_VCENTER | win32con.DT_NOPREFIX
            for (kind, text, color), w, cw in zip(items, widths, cell_ws):
                cref = _colorref(color)
                _draw_icon(mem_dc, kind, cx, cref)
                tx = cx + ICON_W + gap
                win32gui.SetTextColor(mem_dc, cref)
                _draw_text(mem_dc, text, (tx, 0, tx + w + 6, height), flags)
                cx += cw + pad * 2
            win32gui.SetTextColor(mem_dc, _colorref("#8b949e"))
            _draw_text(mem_dc, close_text, (cx, 0, cx + close_w + 6, height), flags)

            win32gui.BitBlt(dc, 0, 0, total_w, height, mem_dc, 0, 0, win32con.SRCCOPY)
            win32gui.SelectObject(mem_dc, old_brush)
            win32gui.DeleteObject(br_bg)
            win32gui.DeleteObject(br_border)
            win32gui.DeleteObject(bmp)
            win32gui.DeleteDC(mem_dc)
        else:
            win32gui.ShowWindow(hwnd, win32con.SW_HIDE)

        win32gui.SelectObject(dc, old_font)
        win32gui.DeleteObject(font)
        win32gui.ReleaseDC(hwnd, dc)

    def _wnd_proc(self, hwnd: int, msg: int, wparam, lparam):
        if msg == win32con.WM_PAINT:
            _hdc, ps = win32gui.BeginPaint(hwnd)
            self._draw(hwnd)
            win32gui.EndPaint(hwnd, ps)
            return 0
        if msg == WM_APP_UPDATE:
            win32gui.InvalidateRect(hwnd, None, False)
            return 0
        if msg == win32con.WM_LBUTTONDOWN:
            self.hide()
            return 0
        if msg == win32con.WM_DESTROY:
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def _run(self) -> None:
        wc = win32gui.WNDCLASS()
        wc.lpfnWndProc = self._wnd_proc
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpszClassName = "BtBatteryTrayBarClass"
        wc.hbrBackground = win32gui.GetStockObject(win32con.BLACK_BRUSH)
        try:
            win32gui.RegisterClass(wc)
        except win32gui.error:
            pass

        hwnd = win32gui.CreateWindowEx(
            win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_TOPMOST | win32con.WS_EX_LAYERED,
            wc.lpszClassName,
            "设备电量条",
            win32con.WS_POPUP,
            0, 0, 10, CELL_H,
            0, 0, wc.hInstance, None,
        )
        win32gui.SetLayeredWindowAttributes(hwnd, 0, 255, win32con.LWA_ALPHA)
        self._hwnd = hwnd
        self._ready.set()
        self._draw(hwnd)
        win32gui.PumpMessages()
        self._hwnd = None
