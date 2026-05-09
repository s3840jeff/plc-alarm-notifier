# PLC 警報通知系統｜實作計畫書

> **Alarm Notification System for Industrial Parking**
> 版本：v1.0　｜　日期：2025-06　｜　適用平台：Raspberry Pi OS Lite 64-bit / Ubuntu Server 22.04

---

## 目錄

1. [專案概述](#1-專案概述)
2. [系統架構](#2-系統架構)
3. [專案目錄結構](#3-專案目錄結構)
4. [設定檔規格](#4-設定檔規格)
5. [核心程式碼說明](#5-核心程式碼說明)
6. [開發環境設置](#6-開發環境設置)
7. [樹莓派部署流程](#7-樹莓派部署流程)
8. [systemd 服務設定](#8-systemd-服務設定)
9. [未來擴充指引](#9-未來擴充指引)
10. [測試計畫](#10-測試計畫)
11. [開發里程碑](#11-開發里程碑)
12. [附錄：FX5U SLMP 協定參考](#附錄fx5u-slmp-協定參考)

---

## 1. 專案概述

本系統為機械停車場上位機警報通知解決方案，目標是在 PLC 發生警報時，即時透過多種管道（Discord Bot、LINE Bot、SMS 等）通知相關人員。

設計上強調**高度可擴充性**，以插件（Plugin）架構分離「通訊協定層」、「業務邏輯層」與「通知管道層」，使不同廠牌 PLC、不同點位設計、不同通知目標均可在不改動核心程式的情況下靈活擴充。

### 1.1 核心設計目標

| 目標 | 說明 |
|------|------|
| **模組化架構** | PLC 驅動、Alarm 規則、通知管道各自獨立，互不耦合 |
| **低成本部署** | 以 Raspberry Pi 4 為主要硬體，輔以 4G 網路 |
| **多站點適用** | 同一套程式框架可套用至不同廠商 PLC 與不同地點 |
| **高穩定性** | systemd 守護程式確保程式崩潰自動重啟，日誌完整保留 |
| **易維護性** | YAML 設定檔集中管理所有參數，不需修改程式碼即可調整站點設定 |

### 1.2 目前已知規格（首期站點）

| 項目 | 規格 |
|------|------|
| PLC 型號 | Mitsubishi FX5U |
| 通訊協定 | MC Protocol（SLMP，TCP port 5000） |
| Alarm 判斷點位 | D100 |
| Alarm 狀態值 | `1` = 正常，`2` = 警報 |
| 上位機硬體 | Raspberry Pi 4 Model B（4GB） |
| 網路方案 | 4G LTE（USB Dongle / HAT） |
| 通知管道 | Discord Webhook（首期），預留 LINE Bot、SMS |

---

## 2. 系統架構

### 2.1 總體架構

```
┌─────────────────────────────────────────────────────────┐
│                      PLC 設備層                          │
│        Mitsubishi FX5U / Delta / Siemens ...            │
└───────────────────────┬─────────────────────────────────┘
                        │  RS-485 / Ethernet（Modbus / SLMP）
┌───────────────────────▼─────────────────────────────────┐
│            通訊協定驅動層（Drivers）                      │
│   fx5u_slmp.py  │  modbus_tcp.py  │  modbus_rtu.py      │
└───────────────────────┬─────────────────────────────────┘
                        │  標準化資料結構 DeviceValue
┌───────────────────────▼─────────────────────────────────┐
│              Alarm 引擎層（Alarm Engine）                 │
│      alarm_engine.py：讀取規則 → 比對 → 觸發事件         │
└───────────────────────┬─────────────────────────────────┘
                        │  AlarmEvent 事件物件
┌───────────────────────▼─────────────────────────────────┐
│              通知管道層（Notifiers）                      │
│  discord.py │ line_bot.py │ sms_twilio.py │ webhook.py  │
└─────────────────────────────────────────────────────────┘
```

### 2.2 資料流說明

```
Alarm Engine
    │
    ├─[每 3 秒]─→ Driver.read_device(D, 100)
    │                   │
    │             DeviceValue{ value=2 }
    │                   │
    ├─[比對規則]──→ 條件成立（eq 2）
    │                   │
    ├─[狀態機]───→ 狀態：正常 → 觸發
    │                   │
    └─[廣播]────→ NotifierManager.notify(AlarmEvent)
                        │
              ┌─────────┼─────────┐
              ▼         ▼         ▼
          Discord     LINE      SMS
         Webhook     Bot API   Twilio
```

### 2.3 Alarm 狀態機

```
         [值 == 2]
正常(NORMAL) ────────→ 觸發(ACTIVE)
      ↑                     │
      │      [值 == 1]      │
      └─────────────────────┘
        發送「警報解除」通知
```

> **設計重點**：警報在同一次連續觸發中只發送一次通知，避免每個輪詢週期重複發送。

---

## 3. 專案目錄結構

```
plc-alarm-notifier/
├── main.py                        # 主程式進入點
├── requirements.txt               # Python 依賴清單
│
├── config/
│   ├── site_config.yaml           # 站點設定（點位、輪詢間隔等）
│   ├── site_config.example.yaml   # 範例設定（納入 git）
│   └── notifiers.yaml             # 通知管道設定（Token、Webhook URL）
│
├── core/
│   ├── __init__.py
│   ├── alarm_engine.py            # Alarm 判斷核心
│   ├── event.py                   # AlarmEvent 資料類別
│   ├── notifier_manager.py        # 通知器管理與動態載入
│   └── scheduler.py               # 非同步輪詢排程器
│
├── drivers/                       # PLC 通訊驅動（每廠商一個檔案）
│   ├── __init__.py
│   ├── base_driver.py             # 抽象基底類別（介面定義）
│   ├── fx5u_slmp.py               # Mitsubishi FX5U（SLMP 協定）
│   ├── modbus_tcp.py              # 通用 Modbus TCP
│   └── modbus_rtu.py              # 通用 Modbus RTU（RS-485）
│
├── notifiers/                     # 通知管道插件
│   ├── __init__.py
│   ├── base_notifier.py           # 抽象基底類別
│   ├── discord_notifier.py        # Discord Webhook
│   ├── line_notifier.py           # LINE Bot / Notify
│   └── sms_twilio.py              # Twilio SMS（預留）
│
├── utils/
│   ├── __init__.py
│   ├── logger.py                  # 統一日誌（loguru）
│   └── config_loader.py           # YAML 設定讀取與驗證
│
├── tests/
│   ├── conftest.py
│   ├── test_alarm_engine.py
│   ├── test_drivers.py
│   └── test_notifiers.py
│
├── scripts/
│   └── install.sh                 # 樹莓派一鍵安裝腳本
│
├── systemd/
│   └── plc-alarm.service          # systemd 服務設定
│
└── .vscode/
    ├── settings.json
    ├── launch.json                # Debug 設定
    └── extensions.json            # 推薦延伸模組清單
```

---

## 4. 設定檔規格

### 4.1 `config/site_config.yaml`

```yaml
# ──────────────────────────────────────────
# 站點基本資訊
# ──────────────────────────────────────────
site:
  name: "台中停車場-A棟"
  id: "TC-A-001"
  timezone: "Asia/Taipei"

# ──────────────────────────────────────────
# PLC 連線設定
# ──────────────────────────────────────────
plc:
  driver: "fx5u_slmp"         # 對應 drivers/ 下的模組名稱
  host: "192.168.1.10"        # PLC IP 位址
  port: 5000                  # SLMP 預設 Port
  poll_interval: 3            # 輪詢間隔（秒）
  timeout: 5                  # 連線逾時（秒）
  retry_count: 3              # 失敗重試次數
  retry_delay: 5              # 重試間隔（秒）

# ──────────────────────────────────────────
# Alarm 規則定義（可定義多個）
# ──────────────────────────────────────────
alarms:
  - id: "ALM-001"
    description: "停車設備主警報"
    device: "D"               # 裝置類型（D=資料暫存器）
    address: 100              # 點位位址（D100）
    trigger_condition:
      operator: "eq"          # eq / ne / gt / lt / gte / lte
      value: 2                # 值為 2 時觸發
    recover_condition:
      operator: "eq"
      value: 1                # 值恢復為 1 時解除
    severity: "critical"      # critical / warning / info
    notifiers:                # 此 alarm 要通知哪些管道
      - "discord"
      - "line"

  # 範例：第二個 alarm 點位
  - id: "ALM-002"
    description: "感應器異常"
    device: "M"
    address: 10
    trigger_condition:
      operator: "eq"
      value: 1
    recover_condition:
      operator: "eq"
      value: 0
    severity: "warning"
    notifiers:
      - "discord"
```

### 4.2 `config/notifiers.yaml`

```yaml
# ──────────────────────────────────────────
# Discord Webhook 設定
# ──────────────────────────────────────────
discord:
  enabled: true
  webhook_url: "https://discord.com/api/webhooks/YOUR_ID/YOUR_TOKEN"
  mention_role_id: ""          # 選填，觸發時 @角色，留空則不 mention
  mention_on_recover: false    # 解除時是否也 mention

# ──────────────────────────────────────────
# LINE Bot 設定
# ──────────────────────────────────────────
line:
  enabled: false
  channel_access_token: "YOUR_CHANNEL_ACCESS_TOKEN"
  to: "C1234567890abcdef"      # LINE 群組 ID（C 開頭）或使用者 ID（U 開頭）

# ──────────────────────────────────────────
# SMS（Twilio）設定
# ──────────────────────────────────────────
sms:
  enabled: false
  provider: "twilio"
  account_sid: "ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
  auth_token: "your_auth_token"
  from_number: "+886xxxxxxxxx"
  to_numbers:
    - "+886912345678"
    - "+886923456789"
```

> ⚠️ **安全提醒**：`notifiers.yaml` 含有機密 Token，務必加入 `.gitignore`，不可推送至 Git Repository。

---

## 5. 核心程式碼說明

### 5.1 `core/event.py` — AlarmEvent 資料類別

```python
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlarmState(str, Enum):
    TRIGGERED = "triggered"
    RECOVERED = "recovered"


@dataclass
class AlarmEvent:
    alarm_id: str
    description: str
    site_id: str
    site_name: str
    device: str
    address: int
    value: int | float
    severity: Severity
    state: AlarmState
    triggered_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def timestamp_iso(self) -> str:
        return self.triggered_at.isoformat()

    @property
    def device_tag(self) -> str:
        return f"{self.device}{self.address}"
```

---

### 5.2 `drivers/base_driver.py` — 抽象驅動基底

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
import time


@dataclass
class DeviceValue:
    device: str          # 例：'D'
    address: int         # 例：100
    value: int | float
    timestamp: float = field(default_factory=time.time)


class BaseDriver(ABC):
    """所有 PLC 驅動必須繼承此類別，確保介面一致性。"""

    def __init__(self, config: dict):
        self._config = config
        self._connected = False

    @abstractmethod
    def connect(self) -> bool:
        """建立與 PLC 的連線，成功回傳 True。"""
        ...

    @abstractmethod
    def read_device(self, device: str, address: int) -> DeviceValue:
        """讀取指定裝置的單一點位值。"""
        ...

    @abstractmethod
    def disconnect(self) -> None:
        """關閉連線並釋放資源。"""
        ...

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.disconnect()
```

---

### 5.3 `drivers/fx5u_slmp.py` — FX5U SLMP 驅動

```python
import socket
import struct
import time
from .base_driver import BaseDriver, DeviceValue
from utils.logger import logger


class FX5USLMPDriver(BaseDriver):
    """
    Mitsubishi FX5U 驅動，使用 SLMP 3E Frame（TCP）。
    預設 Port：5000
    """

    # 裝置代碼對照表（Binary 模式）
    DEVICE_CODE = {
        'D': 0xA8,   # 資料暫存器
        'M': 0x90,   # 內部繼電器
        'X': 0x9C,   # 輸入繼電器
        'Y': 0x9D,   # 輸出繼電器
        'R': 0xAF,   # 文件暫存器
    }

    def connect(self) -> bool:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(self._config['timeout'])
            self._sock.connect((self._config['host'], self._config['port']))
            self._connected = True
            logger.info(f"FX5U 連線成功：{self._config['host']}:{self._config['port']}")
            return True
        except Exception as e:
            logger.error(f"FX5U 連線失敗：{e}")
            return False

    def read_device(self, device: str, address: int) -> DeviceValue:
        """讀取單一字元裝置（Word 單位）。"""
        frame = self._build_read_frame(device, address, count=1)
        self._sock.sendall(frame)
        response = self._sock.recv(256)
        value = struct.unpack_from('<H', response, 11)[0]  # Little-Endian Uint16
        return DeviceValue(device=device, address=address, value=value)

    def _build_read_frame(self, device: str, address: int, count: int) -> bytes:
        """組建 SLMP 3E Frame（Batch Read in Word Units，Command 0x0401）。"""
        dev_code = self.DEVICE_CODE[device]
        # Request Data（不含標頭）
        request_data = struct.pack(
            '<HHIBBH',
            0x0010,       # CPU 監視計時器
            0x0401,       # Command：Batch Read
            0x0000,       # Subcommand：Word 單位
            address & 0xFF, (address >> 8) & 0xFF, (address >> 16) & 0xFF,  # 起始位址（3 Bytes）
            dev_code,     # 裝置代碼
            count,        # 讀取點數
        )
        # 3E Frame 標頭
        header = struct.pack(
            '<HBBHBH',
            0x5000,       # 副標題
            0x00,         # Network No.
            0xFF,         # PC No.
            0x03FF,       # I/O No.
            0x00,         # Station No.
            len(request_data),  # 資料長度
        )
        return header + request_data

    def disconnect(self) -> None:
        if self._sock:
            self._sock.close()
        self._connected = False
        logger.info("FX5U 連線已關閉")
```

---

### 5.4 `core/alarm_engine.py` — Alarm 引擎

```python
import asyncio
from typing import Callable
from core.event import AlarmEvent, AlarmState, Severity
from drivers.base_driver import BaseDriver
from utils.logger import logger


class AlarmEngine:
    """
    輪詢 PLC 點位，依規則判斷是否觸發警報。
    採用狀態機設計，每次警報只發送一次通知。
    """

    OPERATORS = {
        'eq':  lambda a, b: a == b,
        'ne':  lambda a, b: a != b,
        'gt':  lambda a, b: a >  b,
        'lt':  lambda a, b: a <  b,
        'gte': lambda a, b: a >= b,
        'lte': lambda a, b: a <= b,
    }

    def __init__(self, driver: BaseDriver, alarm_configs: list, site_config: dict):
        self._driver = driver
        self._configs = alarm_configs
        self._site = site_config
        # 狀態記憶：alarm_id → bool（True = 目前處於觸發中）
        self._active: dict[str, bool] = {c['id']: False for c in alarm_configs}
        self._on_event_callbacks: list[Callable] = []

    def on_event(self, callback: Callable[[AlarmEvent], None]):
        """註冊警報事件回呼（供 NotifierManager 使用）。"""
        self._on_event_callbacks.append(callback)

    async def poll_once(self):
        """執行一次輪詢，檢查所有 Alarm 規則。"""
        for cfg in self._configs:
            try:
                dv = self._driver.read_device(cfg['device'], cfg['address'])
                self._evaluate(cfg, dv.value)
            except Exception as e:
                logger.warning(f"讀取 {cfg['device']}{cfg['address']} 失敗：{e}")

    def _evaluate(self, cfg: dict, value: int | float):
        alarm_id = cfg['id']
        is_triggered = self._check(value, cfg['trigger_condition'])
        is_recovered = self._check(value, cfg['recover_condition'])

        if is_triggered and not self._active[alarm_id]:
            self._active[alarm_id] = True
            self._fire_event(cfg, value, AlarmState.TRIGGERED)

        elif is_recovered and self._active[alarm_id]:
            self._active[alarm_id] = False
            self._fire_event(cfg, value, AlarmState.RECOVERED)

    def _check(self, value, condition: dict) -> bool:
        op = self.OPERATORS.get(condition['operator'])
        return op(value, condition['value']) if op else False

    def _fire_event(self, cfg: dict, value, state: AlarmState):
        event = AlarmEvent(
            alarm_id=cfg['id'],
            description=cfg['description'],
            site_id=self._site['id'],
            site_name=self._site['name'],
            device=cfg['device'],
            address=cfg['address'],
            value=value,
            severity=Severity(cfg.get('severity', 'warning')),
            state=state,
        )
        logger.info(f"AlarmEvent [{state}] {cfg['id']} | {cfg['device']}{cfg['address']} = {value}")
        for cb in self._on_event_callbacks:
            asyncio.create_task(cb(event))
```

---

### 5.5 `notifiers/base_notifier.py` — 通知器抽象基底

```python
import asyncio
from abc import ABC, abstractmethod
from core.event import AlarmEvent
from utils.logger import logger


class BaseNotifier(ABC):
    """所有通知管道必須繼承此類別。"""

    def __init__(self, config: dict):
        self._config = config

    @abstractmethod
    async def send(self, event: AlarmEvent) -> bool:
        """發送通知，成功回傳 True。"""
        ...

    async def send_with_retry(self, event: AlarmEvent, max_retry: int = 3) -> bool:
        """帶指數退避的重試包裝器。"""
        for attempt in range(max_retry):
            try:
                success = await self.send(event)
                if success:
                    return True
            except Exception as e:
                logger.warning(f"{self.__class__.__name__} 第 {attempt+1} 次失敗：{e}")
            await asyncio.sleep(2 ** attempt)   # 1s → 2s → 4s
        logger.error(f"{self.__class__.__name__} 達到最大重試次數，放棄此通知")
        return False
```

---

### 5.6 `notifiers/discord_notifier.py` — Discord Webhook

```python
import aiohttp
from core.event import AlarmEvent, AlarmState, Severity
from .base_notifier import BaseNotifier
from utils.logger import logger

SEVERITY_COLOR = {
    Severity.CRITICAL: 0xFF0000,   # 紅
    Severity.WARNING:  0xFFAA00,   # 橘
    Severity.INFO:     0x00AAFF,   # 藍
}

STATE_EMOJI = {
    AlarmState.TRIGGERED: "🚨",
    AlarmState.RECOVERED: "✅",
}


class DiscordNotifier(BaseNotifier):

    async def send(self, event: AlarmEvent) -> bool:
        emoji = STATE_EMOJI[event.state]
        color = SEVERITY_COLOR[event.severity] if event.state == AlarmState.TRIGGERED else 0x00CC66

        mention = ""
        if event.state == AlarmState.TRIGGERED and self._config.get('mention_role_id'):
            mention = f"<@&{self._config['mention_role_id']}>"

        payload = {
            "content": mention or None,
            "embeds": [{
                "title": f"{emoji} [{event.state.upper()}] {event.alarm_id}",
                "description": event.description,
                "color": color,
                "fields": [
                    {"name": "📍 站點",   "value": event.site_name,   "inline": True},
                    {"name": "🔌 點位",   "value": event.device_tag,  "inline": True},
                    {"name": "📊 當前值", "value": str(event.value),  "inline": True},
                    {"name": "⚠️ 等級",  "value": event.severity,    "inline": True},
                ],
                "footer": {"text": f"Site ID: {event.site_id}"},
                "timestamp": event.timestamp_iso,
            }]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(self._config['webhook_url'], json=payload) as r:
                if r.status == 204:
                    logger.info(f"Discord 通知成功：{event.alarm_id}")
                    return True
                logger.warning(f"Discord 回傳 HTTP {r.status}")
                return False
```

---

### 5.7 `main.py` — 主程式進入點

```python
import asyncio
import importlib
from utils.config_loader import load_config
from utils.logger import logger
from core.alarm_engine import AlarmEngine
from core.notifier_manager import NotifierManager


async def main():
    # 載入設定
    site_cfg = load_config("config/site_config.yaml")
    notifier_cfg = load_config("config/notifiers.yaml")

    # 動態載入 PLC 驅動
    driver_module = importlib.import_module(f"drivers.{site_cfg['plc']['driver']}")
    driver_class = next(
        cls for name, cls in vars(driver_module).items()
        if isinstance(cls, type) and name != 'BaseDriver'
    )
    driver = driver_class(site_cfg['plc'])

    if not driver.connect():
        logger.critical("PLC 連線失敗，程式終止")
        return

    # 初始化通知器管理員
    notifier_mgr = NotifierManager(notifier_cfg)

    # 初始化 Alarm 引擎
    engine = AlarmEngine(driver, site_cfg['alarms'], site_cfg['site'])
    engine.on_event(notifier_mgr.dispatch)

    # 開始輪詢
    interval = site_cfg['plc']['poll_interval']
    logger.info(f"開始輪詢，間隔 {interval} 秒")
    try:
        while True:
            await engine.poll_once()
            await asyncio.sleep(interval)
    except KeyboardInterrupt:
        logger.info("收到中斷訊號，程式結束")
    finally:
        driver.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
```

---

## 6. 開發環境設置

### 6.1 必裝軟體（開發機）

| 軟體 | 版本 | 用途 |
|------|------|------|
| Python | 3.11+ | 主要開發語言 |
| VS Code | 最新版 | IDE |
| Git | 最新版 | 版本控制 |
| Docker Desktop | 選裝 | 本地模擬環境 |

### 6.2 VS Code 必裝延伸模組

```json
// .vscode/extensions.json
{
  "recommendations": [
    "ms-python.python",              // Python 語言支援
    "ms-python.pylance",             // 型別提示、IntelliSense
    "ms-python.black-formatter",     // 自動格式化
    "ms-python.flake8",              // Linter
    "redhat.vscode-yaml",            // YAML 語法支援（設定檔）
    "ms-vscode-remote.remote-ssh",   // SSH 直連樹莓派開發
    "eamodio.gitlens",               // Git 歷史視覺化
    "ms-python.isort",               // import 排序
    "njpwerner.autodocstring"        // Python docstring 自動產生
  ]
}
```

### 6.3 VS Code 工作區設定

```json
// .vscode/settings.json
{
  "python.defaultInterpreterPath": "./venv/bin/python",
  "editor.formatOnSave": true,
  "[python]": {
    "editor.defaultFormatter": "ms-python.black-formatter",
    "editor.codeActionsOnSave": {
      "source.organizeImports": "explicit"
    }
  },
  "python.linting.flake8Enabled": true,
  "flake8.args": ["--max-line-length=100"],
  "yaml.schemas": {
    "./schemas/site_config_schema.json": "config/site_config.yaml"
  },
  "files.exclude": {
    "**/__pycache__": true,
    "**/*.pyc": true,
    ".pytest_cache": true
  }
}
```

### 6.4 VS Code Debug 設定

```json
// .vscode/launch.json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "Run Main",
      "type": "python",
      "request": "launch",
      "program": "${workspaceFolder}/main.py",
      "console": "integratedTerminal",
      "justMyCode": false
    },
    {
      "name": "Run Tests",
      "type": "python",
      "request": "launch",
      "module": "pytest",
      "args": ["-v", "tests/"],
      "console": "integratedTerminal"
    }
  ]
}
```

### 6.5 Remote-SSH 開發流程

使用 VS Code Remote-SSH 直接連線至樹莓派，實現「在 Windows/Mac 寫程式、在樹莓派執行」：

```bash
# 1. 樹莓派啟用 SSH
sudo raspi-config  # Interface > SSH > Enable

# 2. 開發機產生 SSH Key
ssh-keygen -t ed25519 -C "your_email@example.com"

# 3. 複製公鑰至樹莓派
ssh-copy-id pi@192.168.x.x

# 4. VS Code：F1 > Remote-SSH: Connect to Host
#    輸入：pi@192.168.x.x
```

---

## 7. 樹莓派部署流程

### 7.1 OS 安裝與初始設定

```bash
# ── Step 1：燒錄 OS ───────────────────────────────
# 使用 Raspberry Pi Imager 燒錄 Raspberry Pi OS Lite 64-bit
# 燒錄前在 Imager 進階設定中：
#   ✅ 啟用 SSH
#   ✅ 設定 WiFi（初次連線用）
#   ✅ 設定 hostname（例：parking-tc-a）
#   ✅ 設定使用者名稱與密碼

# ── Step 2：首次開機更新 ──────────────────────────
sudo apt update && sudo apt upgrade -y

# ── Step 3：安裝必要套件 ──────────────────────────
sudo apt install -y \
  python3.11 python3.11-venv python3-pip \
  git curl wget \
  modemmanager network-manager

# 啟用 ModemManager（4G 網路管理）
sudo systemctl enable ModemManager NetworkManager
sudo systemctl start ModemManager NetworkManager
```

### 7.2 4G 網路設定

```bash
# 插入 USB 4G Dongle 後確認識別
lsusb
mmcli -L   # 列出 Modem

# 設定 APN（依電信商調整）
# 中華電信 IoT：internet
# 台哥大：internet
# 遠傳：internet
sudo nmcli connection add \
  type gsm \
  ifname '*' \
  con-name '4g-iot' \
  apn 'internet'

sudo nmcli connection up 4g-iot

# 確認連線
ip addr show
curl --interface usb0 https://api.ipify.org
```

### 7.3 專案部署

```bash
# ── Clone 專案 ────────────────────────────────────
git clone https://github.com/yourorg/plc-alarm-notifier.git
cd plc-alarm-notifier

# ── 建立 Python 虛擬環境 ──────────────────────────
python3.11 -m venv venv
source venv/bin/activate

# ── 安裝依賴 ──────────────────────────────────────
pip install -r requirements.txt

# ── 設定站點設定檔 ────────────────────────────────
cp config/site_config.example.yaml config/site_config.yaml
cp config/notifiers.example.yaml config/notifiers.yaml

nano config/site_config.yaml   # 填入 PLC IP 與點位
nano config/notifiers.yaml     # 填入 Discord Webhook URL

# ── 測試執行 ──────────────────────────────────────
python main.py
```

### 7.4 `requirements.txt`

```
# PLC 通訊
pymodbus==3.6.4

# 非同步 HTTP（Discord、LINE）
aiohttp==3.9.3

# 設定檔
pyyaml==6.0.1

# 日誌
loguru==0.7.2

# 測試
pytest==8.1.1
pytest-asyncio==0.23.5

# 開發工具（不部署至生產環境）
black==24.3.0
flake8==7.0.0
isort==5.13.2
```

---

## 8. systemd 服務設定

```ini
# /etc/systemd/system/plc-alarm.service

[Unit]
Description=PLC Alarm Notification System
Documentation=https://github.com/yourorg/plc-alarm-notifier
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=pi
Group=pi
WorkingDirectory=/home/pi/plc-alarm-notifier
ExecStart=/home/pi/plc-alarm-notifier/venv/bin/python main.py

# 自動重啟設定
Restart=always
RestartSec=10
StartLimitIntervalSec=60
StartLimitBurst=5

# 日誌
StandardOutput=journal
StandardError=journal
SyslogIdentifier=plc-alarm

# 環境變數（如有機密可改用 EnvironmentFile）
# EnvironmentFile=/home/pi/plc-alarm-notifier/.env

[Install]
WantedBy=multi-user.target
```

```bash
# ── 安裝並啟用服務 ───────────────────────────────
sudo cp systemd/plc-alarm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable plc-alarm
sudo systemctl start plc-alarm

# ── 常用管理指令 ──────────────────────────────────
sudo systemctl status plc-alarm      # 查看狀態
sudo systemctl restart plc-alarm     # 重啟服務
journalctl -u plc-alarm -f           # 即時追蹤 log
journalctl -u plc-alarm --since "1 hour ago"  # 查看最近 1 小時 log
```

---

## 9. 未來擴充指引

### 9.1 新增 PLC 廠牌驅動

```
# 範例：新增 Delta DVP 系列（Modbus TCP）
```

1. 在 `drivers/` 下新增 `delta_modbus.py`
2. 繼承 `BaseDriver`，實作三個抽象方法
3. 將 `site_config.yaml` 的 `plc.driver` 改為 `delta_modbus`
4. 框架透過 `importlib` 動態載入，**無需修改核心程式碼**

```python
# drivers/delta_modbus.py 骨架
from .base_driver import BaseDriver, DeviceValue
from pymodbus.client import ModbusTcpClient

class DeltaModbusDriver(BaseDriver):
    def connect(self) -> bool:
        self._client = ModbusTcpClient(self._config['host'], port=self._config['port'])
        return self._client.connect()

    def read_device(self, device: str, address: int) -> DeviceValue:
        result = self._client.read_holding_registers(address, count=1)
        return DeviceValue(device=device, address=address, value=result.registers[0])

    def disconnect(self) -> None:
        self._client.close()
```

### 9.2 新增通知管道

```
# 範例：新增 Telegram Bot
```

1. 在 `notifiers/` 下新增 `telegram_notifier.py`
2. 繼承 `BaseNotifier`，實作 `send(event)` 方法
3. 在 `notifiers.yaml` 加入對應設定區塊
4. `NotifierManager` 自動掃描並載入所有 `enabled: true` 的管道

```python
# notifiers/telegram_notifier.py 骨架
import aiohttp
from .base_notifier import BaseNotifier
from core.event import AlarmEvent

class TelegramNotifier(BaseNotifier):
    async def send(self, event: AlarmEvent) -> bool:
        url = f"https://api.telegram.org/bot{self._config['bot_token']}/sendMessage"
        payload = {
            "chat_id": self._config['chat_id'],
            "text": f"🚨 {event.alarm_id}\n{event.description}\n站點：{event.site_name}",
            "parse_mode": "HTML",
        }
        async with aiohttp.ClientSession() as s:
            r = await s.post(url, json=payload)
            return r.status == 200
```

### 9.3 Web 儀表板（預留擴充）

```bash
pip install fastapi uvicorn websockets
```

```python
# 在 main.py 中同時啟動 FastAPI
# Alarm Engine 觸發時，透過 WebSocket 廣播至前端

# 前端訂閱：ws://Pi_IP:8000/ws/alarms
# 提供即時警報狀態頁面，供管理人員遠端瀏覽
```

### 9.4 支援的擴充方向總覽

| 方向 | 工作量 | 說明 |
|------|--------|------|
| 新增 PLC 驅動 | 低 | 繼承 BaseDriver，實作 3 個方法 |
| 新增通知管道 | 低 | 繼承 BaseNotifier，實作 send() |
| 多點位輪詢 | 無 | 直接在 YAML 新增 alarms 項目 |
| Web 儀表板 | 中 | FastAPI + WebSocket + 前端頁面 |
| 歷史記錄 DB | 中 | SQLite + SQLAlchemy |
| 多站點集中監控 | 高 | MQTT Broker 匯集各站資料 |

---

## 10. 測試計畫

### 10.1 單元測試

```python
# tests/test_alarm_engine.py 範例

import pytest
from unittest.mock import AsyncMock, MagicMock
from core.alarm_engine import AlarmEngine
from core.event import AlarmState


@pytest.fixture
def engine():
    driver = MagicMock()
    alarm_cfgs = [{
        'id': 'ALM-001', 'description': '測試警報',
        'device': 'D', 'address': 100,
        'trigger_condition': {'operator': 'eq', 'value': 2},
        'recover_condition': {'operator': 'eq', 'value': 1},
        'severity': 'critical',
    }]
    site = {'id': 'TEST-001', 'name': '測試站點'}
    return AlarmEngine(driver, alarm_cfgs, site)


@pytest.mark.asyncio
async def test_trigger_fires_once(engine):
    """同一次警報只發送一次通知"""
    events = []
    engine.on_event(lambda e: events.append(e))
    engine._evaluate(engine._configs[0], value=2)
    engine._evaluate(engine._configs[0], value=2)  # 第二次不應再觸發
    assert len(events) == 1
    assert events[0].state == AlarmState.TRIGGERED


@pytest.mark.asyncio
async def test_recover_fires_after_trigger(engine):
    """恢復通知應在觸發後才發送"""
    events = []
    engine.on_event(lambda e: events.append(e))
    engine._evaluate(engine._configs[0], value=2)  # 觸發
    engine._evaluate(engine._configs[0], value=1)  # 恢復
    assert len(events) == 2
    assert events[1].state == AlarmState.RECOVERED
```

### 10.2 整合測試

```bash
# 使用 Modbus TCP Simulator 在開發機模擬 PLC
# 推薦工具：ModRSsim2（Windows）或 diagslave（Linux）

# Linux 快速模擬器
pip install pymodbus
python -c "
from pymodbus.server import StartTcpServer
from pymodbus.datastore import ModbusSlaveContext, ModbusServerContext
from pymodbus.datastore import ModbusSequentialDataBlock
store = ModbusSlaveContext(hr=ModbusSequentialDataBlock(0, [1]*200))
context = ModbusServerContext(slaves=store, single=True)
StartTcpServer(context, address=('0.0.0.0', 502))
"

# 在另一個終端修改 D100 值來模擬警報
python -c "
from pymodbus.client import ModbusTcpClient
c = ModbusTcpClient('localhost', port=502)
c.connect()
c.write_register(100, 2)  # 設為警報
"
```

### 10.3 測試涵蓋範圍

| 測試模組 | 測試內容 |
|---------|---------|
| `test_alarm_engine.py` | 條件比較（eq/ne/gt/lt/gte/lte）、狀態機轉換、重複觸發防護 |
| `test_drivers.py` | Mock Socket 模擬 SLMP 回應、Byte 解碼正確性 |
| `test_notifiers.py` | Mock aiohttp 驗證 Payload 格式、重試機制（指數退避） |
| `test_config_loader.py` | YAML 格式驗證、缺少必要欄位的錯誤處理 |

---

## 11. 開發里程碑

| 階段 | 目標 | 預估工時 | 狀態 |
|------|------|---------|------|
| **Phase 1** | 專案骨架、設定檔結構、BaseDriver / BaseNotifier | 4h | ⬜ 待開始 |
| **Phase 2** | FX5U SLMP Driver 實作與單元測試 | 8h | ⬜ 待開始 |
| **Phase 3** | Alarm Engine 核心邏輯與狀態機測試 | 6h | ⬜ 待開始 |
| **Phase 4** | Discord Notifier + 整合測試 | 4h | ⬜ 待開始 |
| **Phase 5** | 樹莓派部署、systemd 設定、4G 網路驗證 | 4h | ⬜ 待開始 |
| **Phase 6** | LINE Bot Notifier | 4h | ⬜ 次期 |
| **Phase 7** | Web 儀表板（FastAPI + WebSocket） | 16h | ⬜ 次期 |

**首期合計（Phase 1–5）：約 26 小時**

---

## 附錄：FX5U SLMP 協定參考

### SLMP 3E Frame 結構（Batch Read，Command 0x0401）

| 欄位 | Bytes | 值（Hex） | 說明 |
|------|-------|----------|------|
| 副標題 | 2 | `50 00` | 固定 |
| Network No. | 1 | `00` | 固定 |
| PC No. | 1 | `FF` | 固定 |
| I/O No. | 2 | `FF 03` | 固定 |
| Station No. | 1 | `00` | 固定 |
| Data Length | 2 | 可變 | 後續資料長度（Little-Endian） |
| CPU 計時器 | 2 | `10 00` | 逾時（建議 0x0010 = 250ms） |
| Command | 2 | `01 04` | Batch Read |
| Subcommand | 2 | `00 00` | Word 單位 |
| 起始位址 | 3 | `64 00 00` | D100 → 0x000064 |
| 裝置代碼 | 1 | `A8` | D 裝置 |
| 點數 | 2 | `01 00` | 讀取 1 點 |

### 裝置代碼對照

| 裝置 | 代碼（Hex） | 說明 |
|------|------------|------|
| D | `A8` | 資料暫存器（Data Register） |
| M | `90` | 內部繼電器（Internal Relay） |
| X | `9C` | 輸入繼電器（Input） |
| Y | `9D` | 輸出繼電器（Output） |
| R | `AF` | 文件暫存器（File Register） |

### 回應解析

```python
# 回應格式：標頭（11 bytes）+ 資料
# 資料從 offset 11 起，以 Little-Endian Uint16 讀取
import struct

response = b'\x50\x00...'   # 完整回應
value = struct.unpack_from('<H', response, 11)[0]
# D100 值 == value
```

### 常見連線問題

| 問題 | 可能原因 | 解法 |
|------|---------|------|
| 連線逾時 | FX5U 未啟用 SLMP | GX Works3 > 網路設定 > SLMP > Enable |
| 連線逾時 | Port 非 5000 | 確認 FX5U 設定的 Port 號 |
| 讀值錯誤 | 裝置代碼錯誤 | 確認 Binary / ASCII 模式 |
| 讀值固定為 0 | 點位位址錯誤 | 確認 D100 實際位址（十進位/十六進位） |

---

*本文件由開發團隊維護，每次架構變動請同步更新版本號與日期。*
