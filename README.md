# Bluetooth Battery Tray

一个轻量的 Windows 小工具：自动识别**蓝牙设备**与 **2.4G 无线接收器**连接的设备，把各设备的电量百分比显示在**任务栏（系统托盘 + 任务栏电量条）**上。只读查询，不修改任何设备设置，无需厂商驱动。

## 功能

- 🔋 **蓝牙设备**：读取 Windows 系统电量属性（BLE GATT Battery Service 与经典蓝牙耳机），并校验设备容器连接状态，只显示当前真正连着的设备，不显示断开后的旧缓存
- 📡 **2.4G 接收器**：枚举 USB HID 无线接收器，支持通过厂商协议读取电量（已实测 **ATK A87 Pro**、**MCHOSE A7 V3 Pro**）；其他接收器会列出并标注「待适配电量协议」
- 🖥️ **任务栏显示**：
  - 托盘图标实时显示当前最低电量数字，颜色随电量变化（绿 / 黄 / 红）
  - 鼠标悬停查看所有设备电量
  - 可选的任务栏紧凑电量条（纯黑底、圆角样式），只用设备类型图标（键盘 / 鼠标 / 耳机）+ 电量百分比展示，不显示完整设备名；点击电量条可隐藏，在托盘菜单中可再次开启
- 🔄 默认每 30 秒自动刷新，托盘菜单可手动「立即刷新」
- 🔔 **低电量提醒**：设备电量降至 20% 时显示系统通知；电量回升至 25% 后重新启用提醒，可通过参数调整阈值或关闭

## 快速开始

```bat
pip install -r requirements.txt
python -m battery_tray.main
```

也可以直接双击 `run.bat` 启动。

命令行参数：

```bat
python -m battery_tray.main --once         :: 只读取一次并打印到终端
python -m battery_tray.main --interval 60  :: 每 60 秒刷新
python -m battery_tray.main --no-bar       :: 只显示托盘，不显示任务栏电量条
python -m battery_tray.main --low-battery 15 :: 电量低于等于 15% 时提醒
python -m battery_tray.main --low-battery 0  :: 关闭低电量提醒
python -m battery_tray.main --verbose      :: 输出调试日志
```

设备探测（排查新设备、获取 VID/PID 与 HID 接口）：

```bat
python tools/probe_devices.py
```

## 工作原理

| 来源 | 途径 | 说明 |
| :--- | :--- | :--- |
| 蓝牙 | SetupAPI `DEVPKEY_Bluetooth_BatteryLevel` (`{104EA319-6EE2-4701-BD47-8DDBF425BBE5}, 2`) + `DEVPKEY_DeviceContainer_IsConnected` (`{83DA6326-97A6-4088-9453-A1923F573B29}, 15`) | 直接读取 Windows「设置 → 蓝牙和其他设备」所用的电量属性，同时校验连接状态，排除断开后的旧缓存；只读、不额外连接设备 |
| 2.4G 接收器 | `hidapi` 枚举 HID 接口 + 厂商只读查询 | ATK A87 Pro：`373B:1152` / `FF60:0061`，查询 `00 02 96 24`；MCHOSE A7 V3 Pro：`3837:1018` / `FF01:0001`，Report `4D` 查询 `4D 01 01 00 00 09 00 00 08`；均只读、不写设备配置 |

## 适配更多 2.4G 设备

1. 运行 `python tools/probe_devices.py`，记下接收器的 `VID:PID` 与 `Usage Page / Usage`
2. 在 `battery_tray/` 下新增协议模块，实现 `read_xxx_devices() -> list[DeviceReading]`
3. 在 `battery_tray/hid_devices.py` 的 `read_2_4g_devices()` 中调用并登记已支持的 `VID:PID`

## 已知限制

- 只有设备本身向 Windows 上报电量时，蓝牙电量才可见；部分纯经典蓝牙耳机不提供标准电量通道
- 2.4G 接收器依赖厂商私有协议，新设备需要按上面的步骤补充解析逻辑
- 仅支持 Windows 10 / 11

## 参考

- [X-Battery 设备兼容性文档](https://github.com/youmikk/X-Battery/blob/main/docs/COMPATIBILITY.md)
- [Microsoft Q&A: Bluetooth battery level](https://learn.microsoft.com/en-us/answers/questions/1156194/)
