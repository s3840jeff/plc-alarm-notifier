from .base_driver import BaseDriver, DeviceValue
from utils.logger import logger

try:
    from pymodbus.client import ModbusTcpClient
except ImportError:
    ModbusTcpClient = None


class ModbusTCPDriver(BaseDriver):
    """通用 Modbus TCP 驅動。"""

    def connect(self) -> bool:
        if ModbusTcpClient is None:
            logger.error("pymodbus 未安裝，請執行 pip install pymodbus")
            return False
        try:
            self._client = ModbusTcpClient(
                host=self._config['host'],
                port=self._config.get('port', 502),
                timeout=self._config.get('timeout', 5),
            )
            result = self._client.connect()
            self._connected = result
            if result:
                logger.info(f"Modbus TCP 連線成功：{self._config['host']}:{self._config.get('port', 502)}")
            else:
                logger.error("Modbus TCP 連線失敗")
            return result
        except Exception as e:
            logger.error(f"Modbus TCP 連線失敗：{e}")
            return False

    def read_device(self, device: str, address: int) -> DeviceValue:
        # device 'HR' = holding register, 'IR' = input register, 'C' = coil
        if device in ('HR', 'D'):
            result = self._client.read_holding_registers(address, count=1)
            value = result.registers[0]
        elif device == 'IR':
            result = self._client.read_input_registers(address, count=1)
            value = result.registers[0]
        elif device in ('C', 'M'):
            result = self._client.read_coils(address, count=1)
            value = int(result.bits[0])
        else:
            raise ValueError(f"不支援的裝置類型：{device}")
        return DeviceValue(device=device, address=address, value=value)

    def disconnect(self) -> None:
        if hasattr(self, '_client'):
            self._client.close()
        self._connected = False
        logger.info("Modbus TCP 連線已關閉")
