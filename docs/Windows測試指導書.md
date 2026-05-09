# PLC 警報通知系統　Windows 11 測試指導書

> **適用環境**：Windows 11 筆記型電腦（無 PLC 硬體）
> **目的**：在部署至樹莓派前，於開發機上驗證所有功能正確運作

---

## 目錄

1. [測試環境架構說明](#1-測試環境架構說明)
2. [環境準備](#2-環境準備)
3. [第一層測試：自動化單元測試](#3-第一層測試自動化單元測試)
4. [第二層測試：整合測試（含模擬 PLC）](#4-第二層測試整合測試含模擬-plc)
5. [第三層測試：端對端通知測試](#5-第三層測試端對端通知測試)
6. [測試案例清單](#6-測試案例清單)
7. [測試結果記錄表](#7-測試結果記錄表)

---

## 1. 測試環境架構說明

實際部署時，系統架構如下：

```
真實 PLC（FX5U）─── 樹莓派（主程式）─── Discord / LINE
```

在 Windows 11 測試環境中，以**模擬 PLC 伺服器**取代真實硬體：

```
┌─────────────────────────────────────────────────┐
│                  Windows 11 筆電                  │
│                                                   │
│  ┌──────────────────┐    ┌─────────────────────┐ │
│  │  mock_plc_server │    │   main.py（主程式）  │ │
│  │  TCP :5000       │◄───│   讀取 D100          │ │
│  │  HTTP :5001      │    │   觸發警報引擎       │ │
│  │  （模擬 FX5U）   │    │   Web 儀表板 :8000   │ │
│  └──────────────────┘    └──────────┬──────────┘ │
│         ▲ 您透過瀏覽器               │             │
│         │ 控制 D100 值               ▼             │
│  ┌──────┴───────┐         ┌─────────────────────┐ │
│  │  瀏覽器 A    │         │   Discord Webhook   │ │
│  │  /set/D/100/2│         │   （或 LINE Bot）   │ │
│  └──────────────┘         └─────────────────────┘ │
│                                                   │
│  ┌──────────────────────────────────────────────┐ │
│  │  瀏覽器 B：http://localhost:8000（儀表板）    │ │
│  └──────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────┘
```

**測試分三個層次，由淺到深：**

| 層次 | 名稱 | 需要網路 | 需要 Discord | 說明 |
|------|------|---------|------------|------|
| 第一層 | 自動化單元測試 | 否 | 否 | 驗證各模組邏輯正確性 |
| 第二層 | 整合測試 | 否 | 否 | 驗證主程式與模擬 PLC 的整合 |
| 第三層 | 端對端通知測試 | 是 | 是 | 驗證實際通知訊息送達 |

---

## 2. 環境準備

### 2.1 安裝 Python 3.11

1. 前往 https://www.python.org/downloads/ 下載 **Python 3.11.x**（選最新的 3.11 版本）
2. 執行安裝程式，**務必勾選「Add Python to PATH」**，再點選「Install Now」
3. 安裝完成後，開啟 PowerShell（按 Win + X → Windows Terminal 或 PowerShell），確認安裝成功：

```powershell
python --version
# 預期輸出：Python 3.11.x
```

### 2.2 開啟專案資料夾

在 PowerShell 中，切換至專案目錄：

```powershell
cd C:\Users\User\plc-alarm-notifier
```

> 之後所有指令都在這個目錄下執行。

### 2.3 建立 Python 虛擬環境

```powershell
python -m venv venv
```

### 2.4 啟動虛擬環境

```powershell
.\venv\Scripts\Activate.ps1
```

成功後，提示符前方會出現 `(venv)`：
```
(venv) PS C:\Users\User\plc-alarm-notifier>
```

> **若出現「執行原則」錯誤**，請先執行以下指令，再重試：
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```

### 2.5 安裝依賴套件

```powershell
pip install -r requirements.txt
```

等待安裝完成（約需 1–3 分鐘），看到所有套件的 `Successfully installed` 訊息即完成。

### 2.6 建立測試用設定檔

```powershell
# 複製範本（若設定檔尚不存在）
if (-not (Test-Path "config\site_config.yaml")) {
    Copy-Item "config\site_config.example.yaml" "config\site_config.yaml"
}
if (-not (Test-Path "config\notifiers.yaml")) {
    Copy-Item "config\notifiers.example.yaml" "config\notifiers.yaml"
}
```

### 2.7 修改設定檔以指向本機模擬 PLC

開啟 [config/site_config.yaml](../config/site_config.yaml)，將 `plc.host` 改為本機：

```yaml
plc:
  driver: "fx5u_slmp"
  host: "127.0.0.1"    # ← 改為這個（本機）
  port: 5000
  poll_interval: 3
  timeout: 5
  retry_count: 3
  retry_delay: 5
```

> ⚠️ **注意**：測試完成後，部署至樹莓派前，需將 `host` 改回真實 PLC 的 IP 位址。

---

## 3. 第一層測試：自動化單元測試

自動化測試**不需要 PLC、不需要網路**，純粹驗證程式邏輯。

### 3.1 執行全部測試

確認虛擬環境已啟動（提示符有 `(venv)`），執行：

```powershell
pytest tests/ -v
```

### 3.2 預期輸出

```
========================= test session starts ==========================
collected 13 items

tests/test_alarm_engine.py::test_trigger_fires_once         PASSED
tests/test_alarm_engine.py::test_recover_fires_after_trigger PASSED
tests/test_alarm_engine.py::test_no_recover_without_trigger PASSED
tests/test_alarm_engine.py::test_operators[eq-2-2-True]     PASSED
tests/test_alarm_engine.py::test_operators[ne-2-1-True]     PASSED
tests/test_alarm_engine.py::test_operators[gt-3-2-True]     PASSED
tests/test_alarm_engine.py::test_operators[lt-1-2-True]     PASSED
tests/test_alarm_engine.py::test_operators[gte-2-2-True]    PASSED
tests/test_alarm_engine.py::test_operators[lte-2-3-True]    PASSED
tests/test_alarm_engine.py::test_operators[eq-1-2-False]    PASSED
tests/test_alarm_engine.py::test_event_has_target_notifiers PASSED
tests/test_drivers.py::test_build_read_frame_length         PASSED
tests/test_drivers.py::test_build_read_frame_subheader      PASSED
tests/test_drivers.py::test_build_read_frame_command        PASSED
tests/test_drivers.py::test_build_read_frame_device_code    PASSED
tests/test_drivers.py::test_read_device_parses_response     PASSED
tests/test_notifiers.py::test_discord_sends_correct_payload PASSED
tests/test_notifiers.py::test_discord_retry_on_failure      PASSED
tests/test_notifiers.py::test_discord_gives_up_after_max_retry PASSED

========================= 19 passed in x.xx seconds ===================
```

### 3.3 判斷標準

| 結果 | 判斷 |
|------|------|
| 全部 `PASSED` | ✅ 通過 |
| 任何 `FAILED` | ❌ 失敗，查看錯誤訊息 |
| 任何 `ERROR` | ❌ 環境問題，確認套件安裝正確 |

### 3.4 個別模組測試

若只想測試特定模組：

```powershell
# 只測試警報引擎
pytest tests/test_alarm_engine.py -v

# 只測試 PLC 驅動
pytest tests/test_drivers.py -v

# 只測試通知器
pytest tests/test_notifiers.py -v
```

---

## 4. 第二層測試：整合測試（含模擬 PLC）

此層次需要**同時開啟兩個 PowerShell 視窗**。

### 4.1 開啟終端機視窗

需要兩個視窗，請依照以下方式開啟：
- 按 **Win + X** → **Windows Terminal**（或 PowerShell）→ 開啟第一個視窗
- 在 Windows Terminal 中，點選上方的「**+**」按鈕新增第二個分頁
- 在兩個視窗中都切換到專案目錄並啟動虛擬環境：

```powershell
# 在每個視窗都執行
cd C:\Users\User\plc-alarm-notifier
.\venv\Scripts\Activate.ps1
```

---

### 4.2 視窗一：啟動模擬 PLC 伺服器

```powershell
python tests/mock_plc_server.py
```

**正常啟動的輸出：**
```
[SLMP] 模擬伺服器啟動於 0.0.0.0:5000
[控制] HTTP 控制介面啟動於 http://127.0.0.1:5001
[控制]   查看狀態：http://127.0.0.1:5001/status
[控制]   觸發警報：http://127.0.0.1:5001/set/D/100/2
[控制]   解除警報：http://127.0.0.1:5001/set/D/100/1
```

> 保持此視窗開啟，不要關閉。

---

### 4.3 視窗二：啟動主程式

```powershell
python main.py
```

**正常啟動的輸出：**
```
2026-05-09 10:00:00 | INFO | FX5U 連線成功：127.0.0.1:5000
2026-05-09 10:00:00 | INFO | 儀表板啟動於 http://0.0.0.0:8000
2026-05-09 10:00:00 | INFO | 開始輪詢，間隔 3 秒
```

同時視窗一會出現：
```
[SLMP] 連線來自 ('127.0.0.1', XXXXX)
[SLMP] 讀取 D100 = 1
```

若出現以下錯誤，代表 Web 儀表板的 Port 8000 已被其他程式占用。主程式會在連線 PLC 前先檢查 Port，因此此時不會開始輪詢：

```
Web 儀表板啟動失敗：0.0.0.0:8000 已被占用。請先關閉使用此 Port 的程式，或修改 config/site_config.yaml 的 web.port。
Windows 查詢指令：netstat -ano | findstr :8000
找到 PID 後可執行：taskkill /PID <PID> /F
```

處理方式：

```powershell
# 查詢占用 8000 的程式
netstat -ano | findstr :8000

# 找到 PID 後結束該程式（將 XXXX 換成實際 PID）
taskkill /PID XXXX /F
```

若不想關閉該程式，也可以改用其他 Port。開啟 [config/site_config.yaml](../config/site_config.yaml)，將 `web.port` 改成例如 `8001`：

```yaml
web:
  host: "0.0.0.0"
  port: 8001
```

改完後重新執行 `python main.py`，並在瀏覽器開啟 `http://localhost:8001`。後續文件中凡是看到 `http://localhost:8000` 的地方，也請一併改用你設定的新 Port。

---

### 4.4 確認 Web 儀表板

開啟瀏覽器，前往：

```
http://localhost:8000
```

> 若第 4.3 節已將 `web.port` 改為其他值，例如 `8001`，此處請改開 `http://localhost:8001`。

**預期畫面：**
- 標題顯示站點名稱
- 「作用中警報」顯示 **0**
- WebSocket 狀態顯示 **已連線**（綠色）

---

### 4.5 透過瀏覽器控制模擬 PLC

以下操作都在瀏覽器網址列輸入，**不需要另外安裝工具**。

#### 查看目前暫存器狀態

```
http://localhost:5001/status
```

**回應範例：**
```json
{
  "registers": {
    "D": { "100": 1 },
    "M": { "10": 0 }
  }
}
```

#### 觸發警報（設 D100 = 2）

```
http://localhost:5001/set/D/100/2
```

**回應：**
```json
{
  "ok": true,
  "set": "D100 = 2"
}
```

等待約 3–5 秒，查看視窗二的日誌：
```
2026-05-09 10:00:09 | INFO | AlarmEvent [triggered] ALM-001 | D100 = 2
2026-05-09 10:00:09 | INFO | Discord 通知成功：ALM-001
```

同時 Web 儀表板的「作用中警報」數字變為 **1**，並顯示警報卡片。

#### 解除警報（設 D100 = 1）

```
http://localhost:5001/set/D/100/1
```

等待約 3–5 秒，查看日誌：
```
2026-05-09 10:00:15 | INFO | AlarmEvent [recovered] ALM-001 | D100 = 1
2026-05-09 10:00:15 | INFO | Discord 通知成功：ALM-001
```

Web 儀表板的「作用中警報」回到 **0**，歷史記錄新增一筆恢復記錄。

---

### 4.6 停止測試

在**視窗二**按 `Ctrl + C` 停止主程式，在**視窗一**按 `Ctrl + C` 停止模擬伺服器。

---

## 5. 第三層測試：端對端通知測試

此層次需要**真實的 Discord Webhook**，驗證通知訊息是否正確送達。

### 5.1 前置條件

- 已按照安裝指導書第 2.1 節建立 Discord Webhook URL
- 已在 [config/notifiers.yaml](../config/notifiers.yaml) 填入真實的 `webhook_url`

### 5.2 確認 notifiers.yaml 設定

開啟 [config/notifiers.yaml](../config/notifiers.yaml)，確認：

```yaml
discord:
  enabled: true
  webhook_url: "https://discord.com/api/webhooks/你的ID/你的TOKEN"
  mention_role_id: ""
  mention_on_recover: false
```

### 5.3 執行端對端測試

重複第 4.2–4.5 節的步驟，同時觀察：

1. **Discord 頻道**是否收到警報訊息
2. **訊息格式**是否符合預期（見下方）
3. **警報解除**後是否收到解除通知

### 5.4 預期的 Discord 訊息格式

**觸發警報時：**

> 🚨 **[TRIGGERED] ALM-001**
> 停車設備主警報
>
> | 📍 站點 | 🔌 點位 | 📊 當前值 | ⚠️ 等級 |
> |---------|---------|---------|---------|
> | 台中停車場-A棟 | D100 | 2 | critical |
>
> *Site ID: TC-A-001*　（紅色左側邊框）

**解除警報時：**

> ✅ **[RECOVERED] ALM-001**
> 停車設備主警報
>
> | 📍 站點 | 🔌 點位 | 📊 當前值 | ⚠️ 等級 |
> |---------|---------|---------|---------|
> | 台中停車場-A棟 | D100 | 1 | critical |
>
> *Site ID: TC-A-001*　（綠色左側邊框）

### 5.5 LINE Bot 端對端測試（選用）

若已設定 LINE Bot，在 [config/notifiers.yaml](../config/notifiers.yaml) 確認 `line.enabled: true`，重複觸發/解除測試，確認 LINE 群組收到訊息。

---

## 6. 測試案例清單

以下為完整的測試案例，請依序執行並記錄結果。

### 6.1 第一層：自動化測試（TC-A）

| 測試編號 | 測試名稱 | 執行方式 | 通過標準 |
|---------|---------|---------|---------|
| TC-A-001 | 警報引擎：重複觸發防護 | `pytest tests/test_alarm_engine.py::test_trigger_fires_once -v` | PASSED |
| TC-A-002 | 警報引擎：觸發後才能恢復 | `pytest tests/test_alarm_engine.py::test_recover_fires_after_trigger -v` | PASSED |
| TC-A-003 | 警報引擎：未觸發不發恢復 | `pytest tests/test_alarm_engine.py::test_no_recover_without_trigger -v` | PASSED |
| TC-A-004 | 警報引擎：六種比較運算子 | `pytest tests/test_alarm_engine.py::test_operators -v` | 全 7 組 PASSED |
| TC-A-005 | SLMP 驅動：Frame 長度正確 | `pytest tests/test_drivers.py::test_build_read_frame_length -v` | PASSED |
| TC-A-006 | SLMP 驅動：Frame 副標題正確 | `pytest tests/test_drivers.py::test_build_read_frame_subheader -v` | PASSED |
| TC-A-007 | SLMP 驅動：Frame Command 正確 | `pytest tests/test_drivers.py::test_build_read_frame_command -v` | PASSED |
| TC-A-008 | SLMP 驅動：回應解析正確 | `pytest tests/test_drivers.py::test_read_device_parses_response -v` | PASSED |
| TC-A-009 | Discord 通知：Payload 格式正確 | `pytest tests/test_notifiers.py::test_discord_sends_correct_payload -v` | PASSED |
| TC-A-010 | Discord 通知：重試機制運作 | `pytest tests/test_notifiers.py::test_discord_retry_on_failure -v` | PASSED |
| TC-A-011 | Discord 通知：超過重試次數放棄 | `pytest tests/test_notifiers.py::test_discord_gives_up_after_max_retry -v` | PASSED |

---

### 6.2 第二層：整合測試（TC-B）

執行前：啟動模擬 PLC（視窗一）與主程式（視窗二）。

> 若第 4.3 節因 Port 8000 被占用而修改了 `web.port`，本節所有 `http://localhost:8000` 請改用新的 Port。

| 測試編號 | 測試名稱 | 操作步驟 | 通過標準 |
|---------|---------|---------|---------|
| TC-B-001 | 主程式連線至模擬 PLC | 啟動 main.py | 日誌出現「FX5U 連線成功：127.0.0.1:5000」|
| TC-B-002 | Web 儀表板可正常存取 | 瀏覽器開啟 `http://localhost:8000` | 頁面正常顯示，WebSocket 連線狀態為綠色 |
| TC-B-003 | 輪詢正常進行 | 觀察視窗一日誌 | 每 3 秒出現一筆「讀取 D100 = 1」 |
| TC-B-004 | 警報觸發通知 | 瀏覽器開啟 `http://localhost:5001/set/D/100/2`，等待 5 秒 | 日誌出現「AlarmEvent [triggered] ALM-001」|
| TC-B-005 | 警報觸發不重複通知 | 觸發後繼續等待 15 秒（5 個輪詢週期） | 日誌中 ALM-001 觸發事件只出現一次 |
| TC-B-006 | 警報解除通知 | 瀏覽器開啟 `http://localhost:5001/set/D/100/1`，等待 5 秒 | 日誌出現「AlarmEvent [recovered] ALM-001」|
| TC-B-007 | Web 儀表板即時更新（觸發） | 觸發警報後觀察儀表板 | 「作用中警報」數字變為 1，警報卡片出現 |
| TC-B-008 | Web 儀表板即時更新（解除） | 解除警報後觀察儀表板 | 「作用中警報」回到 0，歷史記錄新增一筆 |
| TC-B-009 | 多次觸發解除循環 | 重複執行設 2→1→2→1 各一次 | 每次觸發和解除各產生一筆事件，共 4 筆 |
| TC-B-010 | 主程式重啟後狀態重置 | 重啟 main.py（D100 保持在 1） | 主程式重啟後，警報狀態從「正常」開始 |

---

### 6.3 第三層：端對端通知測試（TC-C）

執行前：確認 notifiers.yaml 已填入真實 Discord Webhook URL。

| 測試編號 | 測試名稱 | 操作步驟 | 通過標準 |
|---------|---------|---------|---------|
| TC-C-001 | Discord 觸發警報通知 | 設 D100=2，等待 5 秒，查看 Discord | Discord 頻道收到帶紅色 Embed 的警報訊息 |
| TC-C-002 | Discord 訊息包含站點名稱 | 同上 | 訊息中「站點」欄位顯示正確的站點名稱 |
| TC-C-003 | Discord 訊息包含點位資訊 | 同上 | 訊息中「點位」欄位顯示「D100」|
| TC-C-004 | Discord 訊息包含當前值 | 同上 | 訊息中「當前值」欄位顯示「2」|
| TC-C-005 | Discord 解除警報通知 | 設 D100=1，等待 5 秒，查看 Discord | Discord 頻道收到帶綠色 Embed 的解除訊息 |
| TC-C-006 | Discord 訊息時間戳正確 | 觀察 Discord 訊息底部時間 | 時間在觸發後 5 秒內，時區正確 |
| TC-C-007 | LINE 觸發警報通知（選用） | 設 D100=2（LINE 已啟用），等待 5 秒 | LINE 群組收到警報訊息 |
| TC-C-008 | LINE 解除警報通知（選用） | 設 D100=1（LINE 已啟用），等待 5 秒 | LINE 群組收到解除訊息 |

---

## 7. 測試結果記錄表

測試完成後，請填寫以下表格作為驗收記錄。

```
測試執行日期：____________________
執行人員：________________________
測試環境：Windows 11，Python 3.11.____
```

### 第一層：自動化測試

| 測試編號 | 測試名稱 | 結果 | 備註 |
|---------|---------|------|------|
| TC-A-001 | 重複觸發防護 | ⬜ Pass / ⬜ Fail | |
| TC-A-002 | 觸發後才能恢復 | ⬜ Pass / ⬜ Fail | |
| TC-A-003 | 未觸發不發恢復 | ⬜ Pass / ⬜ Fail | |
| TC-A-004 | 六種比較運算子 | ⬜ Pass / ⬜ Fail | |
| TC-A-005 | Frame 長度正確 | ⬜ Pass / ⬜ Fail | |
| TC-A-006 | Frame 副標題正確 | ⬜ Pass / ⬜ Fail | |
| TC-A-007 | Frame Command 正確 | ⬜ Pass / ⬜ Fail | |
| TC-A-008 | 回應解析正確 | ⬜ Pass / ⬜ Fail | |
| TC-A-009 | Payload 格式正確 | ⬜ Pass / ⬜ Fail | |
| TC-A-010 | 重試機制運作 | ⬜ Pass / ⬜ Fail | |
| TC-A-011 | 超過重試次數放棄 | ⬜ Pass / ⬜ Fail | |

**第一層小計：______ / 11 通過**

---

### 第二層：整合測試

| 測試編號 | 測試名稱 | 結果 | 備註 |
|---------|---------|------|------|
| TC-B-001 | 主程式連線至模擬 PLC | ⬜ Pass / ⬜ Fail | |
| TC-B-002 | Web 儀表板可正常存取 | ⬜ Pass / ⬜ Fail | |
| TC-B-003 | 輪詢正常進行 | ⬜ Pass / ⬜ Fail | |
| TC-B-004 | 警報觸發通知 | ⬜ Pass / ⬜ Fail | |
| TC-B-005 | 警報觸發不重複通知 | ⬜ Pass / ⬜ Fail | |
| TC-B-006 | 警報解除通知 | ⬜ Pass / ⬜ Fail | |
| TC-B-007 | 儀表板觸發即時更新 | ⬜ Pass / ⬜ Fail | |
| TC-B-008 | 儀表板解除即時更新 | ⬜ Pass / ⬜ Fail | |
| TC-B-009 | 多次觸發解除循環 | ⬜ Pass / ⬜ Fail | |
| TC-B-010 | 重啟後狀態重置 | ⬜ Pass / ⬜ Fail | |

**第二層小計：______ / 10 通過**

---

### 第三層：端對端通知測試

| 測試編號 | 測試名稱 | 結果 | 備註 |
|---------|---------|------|------|
| TC-C-001 | Discord 觸發警報通知 | ⬜ Pass / ⬜ Fail | |
| TC-C-002 | Discord 訊息含站點名稱 | ⬜ Pass / ⬜ Fail | |
| TC-C-003 | Discord 訊息含點位資訊 | ⬜ Pass / ⬜ Fail | |
| TC-C-004 | Discord 訊息含當前值 | ⬜ Pass / ⬜ Fail | |
| TC-C-005 | Discord 解除警報通知 | ⬜ Pass / ⬜ Fail | |
| TC-C-006 | Discord 訊息時間戳正確 | ⬜ Pass / ⬜ Fail | |
| TC-C-007 | LINE 觸發通知（選用） | ⬜ Pass / ⬜ N/A | |
| TC-C-008 | LINE 解除通知（選用） | ⬜ Pass / ⬜ N/A | |

**第三層小計：______ / 6 通過（不含選用項目）**

---

```
總計：______ / 27 通過

整體結論：
⬜ 全部通過 → 可進行樹莓派部署（Phase 5）
⬜ 部分失敗 → 請記錄問題並修正後重新測試

失敗項目說明：
_____________________________________________
_____________________________________________

測試人員簽名：____________________
```

---

## 附錄：常見測試問題

### Q1：執行 pytest 時出現 `ModuleNotFoundError`

```
ModuleNotFoundError: No module named 'core'
```

**原因：** 未在專案根目錄執行，或虛擬環境未啟動。

**解法：**
```powershell
# 確認在正確目錄
cd C:\Users\User\plc-alarm-notifier

# 確認虛擬環境已啟動（提示符有 (venv)）
.\venv\Scripts\Activate.ps1

# 重新執行
pytest tests/ -v
```

---

### Q2：啟動模擬伺服器時出現 Port 已在使用

```
OSError: [WinError 10048] 通常每個通訊端位址...只允許使用一次
```

**原因：** Port 5000 或 5001 已被其他程式占用。

**解法：**
```powershell
# 查詢占用 Port 5000 的程式
netstat -ano | findstr :5000

# 找到 PID 後強制結束（將 XXXX 換成實際 PID）
taskkill /PID XXXX /F
```

---

### Q2-1：啟動主程式時出現 `0.0.0.0:8000` 已被占用

```
Web 儀表板啟動失敗：0.0.0.0:8000 已被占用。請先關閉使用此 Port 的程式，或修改 config/site_config.yaml 的 web.port。
Windows 查詢指令：netstat -ano | findstr :8000
找到 PID 後可執行：taskkill /PID <PID> /F
```

**原因：** Web 儀表板使用的 Port 8000 已被其他程式占用，常見情況是前一次 `python main.py` 尚未完全停止，或其他開發伺服器正在使用 8000。

**補充：** 新版 `main.py` 會先檢查 Web Port，再連線 PLC。若看到這個訊息，代表主程式已安全停止，不需要再處理 PLC 連線。

**解法一：關閉占用 Port 的程式**
```powershell
netstat -ano | findstr :8000
taskkill /PID XXXX /F
```

**解法二：改用其他 Port**

在 [config/site_config.yaml](../config/site_config.yaml) 修改：

```yaml
web:
  host: "0.0.0.0"
  port: 8001
```

重新執行 `python main.py` 後，瀏覽器請改開：

```
http://localhost:8001
```

後續測試案例中原本的 `http://localhost:8000` 也要改成新 Port。

---

### Q3：主程式啟動後馬上退出（PLC 連線失敗）

**原因：** 模擬伺服器尚未啟動，或視窗順序錯誤。

**解法：** 必須先啟動模擬伺服器（視窗一），再啟動主程式（視窗二）。

---

### Q4：Web 儀表板顯示「WebSocket 斷線」

**原因：** 主程式已停止。

**解法：** 重新在視窗二啟動 `python main.py`，儀表板會自動重新連線。

---

### Q5：設定 D100 值後，日誌沒有反應

**確認步驟：**

1. 確認主程式（視窗二）正在執行（有持續的輪詢日誌）
2. 確認設定成功（瀏覽器回應 `{"ok": true}`）
3. 等待至少一個完整的輪詢週期（`poll_interval` 秒，預設 3 秒）
4. 查看 [config/site_config.yaml](../config/site_config.yaml) 中警報條件是否正確設定

---

*測試完成且全部通過後，即可按照《安裝指導書》進行 Phase 5 樹莓派實地部署。*
