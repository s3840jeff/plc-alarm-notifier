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
        response = self._recv_slmp_response()
        # Response: 9-byte header + 2-byte end code + data
        self._ensure_success_response(response)
        value = struct.unpack_from('<H', response, 11)[0]
        return DeviceValue(device=device, address=address, value=value)

    def write_device(self, device: str, address: int, value: int | float) -> None:
        frame = self._build_write_frame(device, address, int(value), count=1)
        self._sock.sendall(frame)
        response = self._recv_slmp_response()
        self._ensure_success_response(response)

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
            0x0050,            # 副標題: bytes 50 00
            0x00,              # Network No.
            0xFF,              # PC No.
            0x03FF,            # I/O No.
            0x00,              # Station No.
            len(request_data), # 資料長度
        )
        return header + request_data

    def _build_write_frame(self, device: str, address: int, value: int, count: int) -> bytes:
        """Build an SLMP 3E batch write frame in word units."""
        dev_code = self.DEVICE_CODE[device]
        request_data = struct.pack(
            '<HHHBBBBHH',
            0x0010,
            0x1401,
            0x0000,
            address & 0xFF,
            (address >> 8) & 0xFF,
            (address >> 16) & 0xFF,
            dev_code,
            count,
            value & 0xFFFF,
        )
        header = struct.pack(
            '<HBBHBH',
            0x0050,
            0x00,
            0xFF,
            0x03FF,
            0x00,
            len(request_data),
        )
        return header + request_data

    def _ensure_success_response(self, response: bytes) -> None:
        if len(response) < 11:
            raise RuntimeError(f"Invalid SLMP response length: {len(response)}")
        end_code = struct.unpack_from('<H', response, 9)[0]
        if end_code != 0x0000:
            raise RuntimeError(f"SLMP command failed: end_code=0x{end_code:04X}")

    def _recv_slmp_response(self) -> bytes:
        header = self._recv_exact(9)
        data_length = struct.unpack_from('<H', header, 7)[0]
        body = self._recv_exact(data_length)
        return header + body

    def _recv_exact(self, size: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < size:
            chunk = self._sock.recv(size - len(chunks))
            if not chunk:
                raise RuntimeError(
                    f"PLC closed connection while receiving SLMP response "
                    f"({len(chunks)}/{size} bytes)"
                )
            chunks.extend(chunk)
        return bytes(chunks)

    def disconnect(self) -> None:
        if hasattr(self, '_sock') and self._sock:
            self._sock.close()
        self._connected = False
        logger.info("FX5U 連線已關閉")
