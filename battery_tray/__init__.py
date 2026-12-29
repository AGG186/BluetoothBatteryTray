"""Windows 蓝牙 / 2.4G 无线设备电量托盘工具。"""

from dataclasses import dataclass

__version__ = "0.1.0"


@dataclass(frozen=True)
class DeviceReading:
    """一台设备的电量读数。"""

    name: str
    level: int | None  # 0-100，None 表示未获取到
    source: str = "蓝牙"  # "蓝牙" / "2.4G"
    charging: bool = False
    detail: str = ""

    @property
    def level_text(self) -> str:
        return f"{self.level}%" if self.level is not None else "--"

    @property
    def kind(self) -> str:
        """设备类型：keyboard / mouse / headset / device。"""
        n = self.name.lower()
        if any(k in n for k in ("keyboard", "键盘", "a87", "atk", "k99", "g87")):
            return "keyboard"
        if any(k in n for k in ("mouse", "鼠标", "a7", "mx ", "g pro", "v3 pro")):
            return "mouse"
        if any(k in n for k in ("head", "耳机", "air2", "w820", "buds", "speaker", "音箱")):
            return "headset"
        return "device"

    @property
    def icon(self) -> str:
        return {
            "keyboard": "⌨",
            "mouse": "🖱",
            "headset": "🎧",
            "device": "🔋",
        }[self.kind]

    def menu_text(self) -> str:
        charge = " ⚡" if self.charging else ""
        return f"{self.icon} {self.level_text}{charge}"
