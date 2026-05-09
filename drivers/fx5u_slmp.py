import socket
import struct
from .base_driver import BaseDriver, DeviceValue
from utils.logger import logger


class FX5USLMPDriver(BaseDriver):
    """
    Mitsubishi FX5U 驅動，使用 SLMP 3E Frame（TCP）。
    預設 Port：5000
    """

    DEVICE_CODE = {
        'D': 0xA8,
        'M': 0x90,
        'X': 0x9C,
        'Y': 0x9D,
        'R': 0xAF,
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
        frame = self._build_read_frame(device, address, count=1)
        self._sock.sendall(frame)
        response = self._sock.recv(256)
        # Response: 9-byte header + 2-byte end code + data
        value = struct.unpack_from('<H', response, 11)[0]
        return DeviceValue(device=device, address=address, value=value)

    def _build_read_frame(self, device: str, address: int, count: int) -> bytes:
        """組建 SLMP 3E Frame（Batch Read in Word Units，Command 0x0401）。"""
        dev_code = self.DEVICE_CODE[device]
        # Request data: timer(2) + command(2) + subcommand(2) + addr(3) + dev_code(1) + count(2)
        request_data = struct.pack(
            '<HHHBBBBH',
            0x0010,                   # CPU 監視計時器
            0x0401,                   # Command：Batch Read
            0x0000,                   # Subcommand：Word 單位
            address & 0xFF,           # 起始位址 Byte 0
            (address >> 8) & 0xFF,    # 起始位址 Byte 1
            (address >> 16) & 0xFF,   # 起始位址 Byte 2
            dev_code,                 # 裝置代碼
            count,                    # 讀取點數
        )
        # 3E Frame 標頭: subheader(2) + net_no(1) + pc_no(1) + io_no(2) + station(1) + length(2)
        header = struct.pack(
            '<HBBHBH',
            0x5000,            # 副標題
            0x00,              # Network No.
            0xFF,              # PC No.
            0x03FF,            # I/O No.
            0x00,              # Station No.
            len(request_data), # 資料長度
        )
        return header + request_data

    def disconnect(self) -> None:
        if hasattr(self, '_sock') and self._sock:
            self._sock.close()
        self._connected = False
        logger.info("FX5U 連線已關閉")
