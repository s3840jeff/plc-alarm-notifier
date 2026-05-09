"""
模擬 Mitsubishi FX5U SLMP Server（本地測試用）

用途：在沒有真實 PLC 的情況下，模擬 FX5U 的 SLMP 通訊，
      讓 main.py 可以在開發機上正常執行。

執行方式：
    python tests/mock_plc_server.py

控制介面（另開瀏覽器或 curl）：
    http://localhost:5001/status              # 查看目前暫存器值
    http://localhost:5001/set/D/100/2         # 設 D100 = 2（觸發警報）
    http://localhost:5001/set/D/100/1         # 設 D100 = 1（解除警報）
    http://localhost:5001/set/M/10/1          # 設 M10 = 1
"""

import socket
import struct
import threading
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

# ── 暫存器初始值 ──────────────────────────────────────────────
# 格式：{裝置代碼(int): {位址(int): 值(int)}}
REGISTERS: dict[int, dict[int, int]] = {
    0xA8: {100: 1},   # D100 = 1（正常）
    0x90: {10: 0},    # M10 = 0（正常）
    0x9C: {},         # X
    0x9D: {},         # Y
    0xAF: {},         # R
}

DEVICE_CODE = {'D': 0xA8, 'M': 0x90, 'X': 0x9C, 'Y': 0x9D, 'R': 0xAF}
CODE_DEVICE = {v: k for k, v in DEVICE_CODE.items()}

LOCK = threading.Lock()


# ── SLMP TCP 伺服器 ────────────────────────────────────────────

def build_slmp_response(value: int | None = None) -> bytes:
    """建立 SLMP 3E Frame 回應（Batch Read / Batch Write）。"""
    data_length = 2 if value is None else 4
    header = struct.pack(
        '<HBBHBH',
        0x00D0,  # 副標題（回應）: bytes D0 00
        0x00,    # Network No.
        0xFF,    # PC No.
        0x03FF,  # I/O No.
        0x00,    # Station No.
        data_length,
    )
    end_code = struct.pack('<H', 0x0000)   # 正常
    value_bytes = b'' if value is None else struct.pack('<H', value)
    return header + end_code + value_bytes


def parse_slmp_request(data: bytes) -> tuple[int, int, int, int | None] | None:
    """從 SLMP 3E Frame 解析命令、裝置代碼、位址與寫入值。"""
    if len(data) < 21:
        return None
    command = struct.unpack_from('<H', data, 11)[0]
    address = data[15] | (data[16] << 8) | (data[17] << 16)
    dev_code = data[18]
    value = None
    if command == 0x1401:
        if len(data) < 23:
            return None
        value = struct.unpack_from('<H', data, 21)[0]
    return command, dev_code, address, value


def handle_client(conn: socket.socket, addr: tuple):
    print(f"[SLMP] 連線來自 {addr}")
    try:
        while True:
            data = conn.recv(256)
            if not data:
                break
            parsed = parse_slmp_request(data)
            if parsed is None:
                print(f"[SLMP] 無法解析請求（長度 {len(data)}）")
                break
            command, dev_code, address, write_value = parsed
            dev_name = CODE_DEVICE.get(dev_code, f"0x{dev_code:02X}")
            if command == 0x0401:
                with LOCK:
                    value = REGISTERS.get(dev_code, {}).get(address, 0)
                print(f"[SLMP] 讀取 {dev_name}{address} = {value}")
                conn.sendall(build_slmp_response(value))
            elif command == 0x1401:
                with LOCK:
                    if dev_code not in REGISTERS:
                        REGISTERS[dev_code] = {}
                    REGISTERS[dev_code][address] = write_value or 0
                print(f"[SLMP] 寫入 {dev_name}{address} = {write_value}")
                conn.sendall(build_slmp_response())
            else:
                print(f"[SLMP] 不支援的命令：0x{command:04X}")
                break
    except (ConnectionResetError, BrokenPipeError):
        pass
    finally:
        conn.close()
        print(f"[SLMP] 連線關閉：{addr}")


def run_slmp_server(host: str = "0.0.0.0", port: int = 5000):
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((host, port))
    server_sock.listen(5)
    print(f"[SLMP] 模擬伺服器啟動於 {host}:{port}")
    while True:
        conn, addr = server_sock.accept()
        t = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
        t.start()


# ── HTTP 控制介面 ──────────────────────────────────────────────

class ControlHandler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass  # 關閉預設 HTTP 日誌

    def do_GET(self):
        parsed = urlparse(self.path)
        parts = [p for p in parsed.path.split('/') if p]

        # GET /status
        if parts == ['status']:
            with LOCK:
                status = {
                    CODE_DEVICE.get(dev_code, f"0x{dev_code:02X}"): regs
                    for dev_code, regs in REGISTERS.items()
                    if regs
                }
            self._json(200, {"registers": status})

        # GET /set/<device>/<address>/<value>
        elif len(parts) == 4 and parts[0] == 'set':
            _, dev_name, addr_str, val_str = parts
            dev_name = dev_name.upper()
            dev_code = DEVICE_CODE.get(dev_name)
            if dev_code is None:
                self._json(400, {"error": f"未知裝置：{dev_name}"})
                return
            try:
                address = int(addr_str)
                value = int(val_str)
            except ValueError:
                self._json(400, {"error": "位址和值必須為整數"})
                return
            with LOCK:
                if dev_code not in REGISTERS:
                    REGISTERS[dev_code] = {}
                REGISTERS[dev_code][address] = value
            msg = f"{dev_name}{address} = {value}"
            print(f"[控制] 設定 {msg}")
            self._json(200, {"ok": True, "set": msg})

        else:
            self._json(404, {"error": "路徑不存在", "usage": {
                "查看狀態": "GET /status",
                "設定值": "GET /set/<裝置>/<位址>/<值>  例：/set/D/100/2",
            }})

    def _json(self, status: int, data: dict):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_control_server(host: str = "127.0.0.1", port: int = 5001):
    server = HTTPServer((host, port), ControlHandler)
    print(f"[控制] HTTP 控制介面啟動於 http://{host}:{port}")
    print(f"[控制]   查看狀態：http://{host}:{port}/status")
    print(f"[控制]   觸發警報：http://{host}:{port}/set/D/100/2")
    print(f"[控制]   解除警報：http://{host}:{port}/set/D/100/1")
    server.serve_forever()


# ── 主程式 ─────────────────────────────────────────────────────

if __name__ == "__main__":
    t_slmp = threading.Thread(target=run_slmp_server, daemon=True)
    t_slmp.start()

    # 控制介面在主執行緒（Ctrl+C 可停止）
    try:
        run_control_server()
    except KeyboardInterrupt:
        print("\n[模擬伺服器] 已停止")
