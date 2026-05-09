# PLC 警報通知系統｜實作進度表

> 最後更新：2026-05-09

---

## 總覽

| 首期（Phase 1–5） | 次期（Phase 6–7） |
|:-----------------:|:-----------------:|
| 4 / 5 完成（Phase 5 待部署） | 2 / 2 完成 |

```
整體進度：██████████  ~100%（程式碼完成度）
```

---

## 各階段詳細狀態

### Phase 1　專案骨架、設定檔結構、BaseDriver / BaseNotifier
**狀態：✅ 完成**　｜　預估：4h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| 目錄結構 | `core/` `drivers/` `notifiers/` `utils/` `tests/` | ✅ |
| 事件資料類別 | `core/event.py` | ✅（含 `target_notifiers` 欄位擴充） |
| 通知器管理員 | `core/notifier_manager.py` | ✅（動態載入 + dispatch） |
| 排程器 | `core/scheduler.py` | ✅ |
| 驅動抽象基底 | `drivers/base_driver.py` | ✅ |
| 通知器抽象基底 | `notifiers/base_notifier.py` | ✅（含指數退避重試） |
| 日誌工具 | `utils/logger.py` | ✅ |
| 設定載入器 | `utils/config_loader.py` | ✅ |
| 站點設定檔 | `config/site_config.yaml` + example | ✅ |
| 通知器設定檔 | `config/notifiers.yaml` + example | ✅ |
| 依賴清單 | `requirements.txt` | ✅ |
| VS Code 設定 | `.vscode/settings.json` `.vscode/launch.json` `.vscode/extensions.json` | ✅ |
| .gitignore | `.gitignore` | ✅ |

---

### Phase 2　FX5U SLMP Driver 實作與單元測試
**狀態：✅ 完成**　｜　預估：8h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| FX5U SLMP 驅動 | `drivers/fx5u_slmp.py` | ✅（3E Frame 完整實作） |
| Modbus TCP 驅動 | `drivers/modbus_tcp.py` | ✅ |
| Modbus RTU 驅動 | `drivers/modbus_rtu.py` | ✅ |
| 驅動單元測試 | `tests/test_drivers.py` | ✅（Frame 長度/副標題/Command/裝置碼/回應解析，共 5 tests） |

---

### Phase 3　Alarm Engine 核心邏輯與狀態機測試
**狀態：✅ 完成**　｜　預估：6h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| Alarm 引擎 | `core/alarm_engine.py` | ✅（狀態機 + 6 種運算子） |
| 測試 fixture | `tests/conftest.py` | ✅ |
| 引擎單元測試 | `tests/test_alarm_engine.py` | ✅（觸發/恢復/重複防護/運算子/notifiers，共 5 tests） |

---

### Phase 4　Discord Notifier + 整合測試
**狀態：✅ 完成**　｜　預估：4h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| Discord 通知器 | `notifiers/discord_notifier.py` | ✅（Embed + mention + 顏色） |
| 主程式入口 | `main.py` | ✅（動態驅動載入 + 輪詢迴圈） |
| 通知器測試 | `tests/test_notifiers.py` | ✅（Payload 驗證/重試/放棄，共 3 tests） |

---

### Phase 5　樹莓派部署、systemd 設定、4G 網路驗證
**狀態：⏳ 程式碼就緒，待實地部署**　｜　預估：4h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| systemd 服務設定 | `systemd/plc-alarm.service` | ✅ |
| 一鍵安裝腳本 | `scripts/install.sh` | ✅ |
| 樹莓派實機部署 | — | ⬜ 待執行 |
| 4G 網路連線驗證 | — | ⬜ 待執行 |
| 與真實 FX5U 通訊測試 | — | ⬜ 待執行 |

---

### Phase 6　LINE Bot Notifier　（次期）
**狀態：✅ 提前完成**　｜　預估：4h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| LINE 通知器 | `notifiers/line_notifier.py` | ✅（Push Message API） |
| LINE 通知器測試 | `tests/test_notifiers.py` | ⬜ 未補充 LINE 測試案例 |

> **備註**：LINE Bot 實作已完成，但 `test_notifiers.py` 目前只含 Discord 測試，LINE 的測試案例尚待補充。

---

### Phase 7　Web 儀表板（FastAPI + WebSocket）　（次期）
**狀態：✅ 完成**　｜　預估：16h

| 項目 | 檔案 | 狀態 |
|------|------|------|
| FastAPI 應用程式 + REST API | `web/app.py` | ✅（`/api/status` `/api/alarms/active` `/api/alarms/history`） |
| WebSocket 廣播機制 | `web/app.py` | ✅（`/ws/alarms`，ConnectionManager，自動清理失效連線） |
| 前端即時狀態頁面 | `web/static/index.html` `style.css` `app.js` | ✅（深色主題，自動重連，作用中警報 + 歷史表格） |
| 與 Alarm Engine 整合 | `main.py` | ✅（`broadcast_alarm` 掛載為 engine callback） |
| 並行執行（uvicorn + 輪詢迴圈） | `main.py` | ✅（`asyncio.gather`） |
| 設定檔支援 | `config/site_config.yaml` | ✅（`web.host` / `web.port`） |

---

## 待辦事項（Next Actions）

1. **Phase 5**：取得樹莓派硬體後執行實地部署與 4G / FX5U 連線驗證
2. **Phase 6 補充**：在 `tests/test_notifiers.py` 補充 LINE Bot 測試案例
3. **Phase 7 後續**：視需求補充 Web 儀表板測試（`tests/test_web.py`）

---

## 測試覆蓋摘要

| 測試模組 | 測試數量 | 狀態 |
|---------|---------|------|
| `test_alarm_engine.py` | 5 | ✅ 通過 |
| `test_drivers.py` | 5 | ✅ 通過 |
| `test_notifiers.py` | 3（Discord） | ✅ 通過，LINE 待補充 |
| `conftest.py` | — | ✅ fixture 完備 |
