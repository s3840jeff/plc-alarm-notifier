from .base_driver import BaseDriver, DeviceValue
from utils.logger import logger

try:
    from pymodbus.client import ModbusSerialClient
except ImportError:
    ModbusSerialClient = None


class ModbusRTUDriver(BaseDriver):
    """通用 Modbus RTU 驅動（RS-485）。"""

    def connect(self) -> bool:
        if ModbusSerialClient is None:
            logger.error("pymodbus 未安裝，請執行 pip install pymodbus")
            return False
        try:
            self._client = ModbusSerialClient(
                port=self._config.get('port', '/dev/ttyUSB0'),
                baudrate=self._config.get('baudrate', 9600),
                bytesize=self._config.get('bytesize', 8),
                parity=self._config.get('parity', 'N'),
                stopbits=self._config.get('stopbits', 1),
                timeout=self._config.get('timeout', 5),
            )
            result = self._client.connect()
            self._connected = result
            if result:
                logger.info(f"Modbus RTU 連線成功：{self._config.get('port')}")
            else:
                logger.error("Modbus RTU 連線失敗")
            return result
        except Exception as e:
            logger.error(f"Modbus RTU 連線失敗：{e}")
            return False

    def read_device(self, device: str, address: int) -> DeviceValue:
        unit_id = self._config.get('unit_id', 1)
        if device in ('HR', 'D'):
            result = self._client.read_holding_registers(address, count=1, slave=unit_id)
            value = result.registers[0]
        elif device in ('C', 'M'):
            result = self._client.read_coils(address, count=1, slave=unit_id)
            value = int(result.bits[0])
        else:
            raise ValueError(f"不支援的裝置類型：{device}")
        return DeviceValue(device=device, address=address, value=value)

    def disconnect(self) -> None:
        if hasattr(self, '_client'):
            self._client.close()
        self._connected = False
        logger.info("Modbus RTU 連線已關閉")
