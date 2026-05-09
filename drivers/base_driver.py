from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import time


@dataclass
class DeviceValue:
    device: str
    address: int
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

    def write_device(self, device: str, address: int, value: int | float) -> None:
        """Write a value to a PLC device when the driver supports it."""
        raise NotImplementedError("This PLC driver does not support device writes")

    @abstractmethod
    def disconnect(self) -> None:
        """關閉連線並釋放資源。"""
        ...

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.disconnect()
