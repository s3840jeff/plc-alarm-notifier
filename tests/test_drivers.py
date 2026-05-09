import struct
import pytest
from unittest.mock import MagicMock, patch
from drivers.fx5u_slmp import FX5USLMPDriver


@pytest.fixture
def driver():
    config = {'host': '192.168.1.10', 'port': 5000, 'timeout': 5}
    return FX5USLMPDriver(config)


def test_build_read_frame_length(driver):
    """3E Frame 總長度：9（標頭）+ 12（請求資料）= 21 bytes"""
    frame = driver._build_read_frame('D', 100, count=1)
    assert len(frame) == 21


def test_build_read_frame_subheader(driver):
    """Frame 開頭應為 SLMP 副標題 0x5000（Little-Endian）"""
    frame = driver._build_read_frame('D', 100, count=1)
    subheader = struct.unpack_from('<H', frame, 0)[0]
    assert subheader == 0x5000


def test_build_read_frame_command(driver):
    """Command 欄位應為 0x0401（Batch Read）"""
    frame = driver._build_read_frame('D', 100, count=1)
    # Command 位於 offset 11（標頭9 + timer2）
    command = struct.unpack_from('<H', frame, 11)[0]
    assert command == 0x0401


def test_build_read_frame_device_code(driver):
    """D 裝置代碼應為 0xA8"""
    frame = driver._build_read_frame('D', 100, count=1)
    # device code 位於 offset 9+6+3 = 18
    dev_code = frame[18]
    assert dev_code == 0xA8


def test_read_device_parses_response(driver):
    """read_device 應正確解析 SLMP 回應中的 Word 值"""
    response = bytearray(13)
    struct.pack_into('<H', response, 11, 42)
    mock_sock = MagicMock()
    mock_sock.recv.return_value = bytes(response)
    driver._sock = mock_sock
    driver._connected = True

    result = driver.read_device('D', 100)
    assert result.value == 42
    assert result.device == 'D'
    assert result.address == 100
