#!/bin/bash
set -e

INSTALL_DIR="/home/pi/plc-alarm-notifier"
SERVICE_NAME="plc-alarm"

echo "=== PLC Alarm Notifier 安裝腳本 ==="

# 安裝系統依賴
sudo apt update && sudo apt install -y python3.11 python3.11-venv python3-pip git

# 建立虛擬環境
cd "$INSTALL_DIR"
python3.11 -m venv venv
source venv/bin/activate

# 安裝 Python 依賴
pip install --upgrade pip
pip install -r requirements.txt

# 建立設定檔（若不存在）
[ ! -f config/site_config.yaml ] && cp config/site_config.example.yaml config/site_config.yaml
[ ! -f config/notifiers.yaml ] && cp config/notifiers.example.yaml config/notifiers.yaml

echo "請編輯設定檔："
echo "  nano $INSTALL_DIR/config/site_config.yaml"
echo "  nano $INSTALL_DIR/config/notifiers.yaml"

# 安裝 systemd 服務
sudo cp systemd/plc-alarm.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE_NAME"

echo "安裝完成！設定好設定檔後執行："
echo "  sudo systemctl start $SERVICE_NAME"
echo "  journalctl -u $SERVICE_NAME -f"
