import csv
import os
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.event import AlarmEvent, AlarmState
from utils.logger import logger

_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ERROR_CODES_PATH = _PROJECT_ROOT / "config" / "error_codes.csv"
_ERROR_CODE_FIELDS = ["code", "message", "note"]

dashboard = FastAPI(title="PLC Alarm Dashboard")
dashboard.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

MAX_HISTORY = 100


class ErrorCodePayload(BaseModel):
    code: str
    message: str = ""
    note: str = ""


class _ConnectionManager:
    def __init__(self):
        self._clients: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._clients.append(ws)
        logger.info(f"Dashboard WS 連線，目前 {len(self._clients)} 個客戶端")

    def disconnect(self, ws: WebSocket):
        if ws in self._clients:
            self._clients.remove(ws)
        logger.info(f"Dashboard WS 斷線，目前 {len(self._clients)} 個客戶端")

    async def broadcast(self, data: dict):
        dead = []
        for ws in self._clients:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.remove(ws)

    @property
    def client_count(self) -> int:
        return len(self._clients)


_manager = _ConnectionManager()
_history: deque[dict] = deque(maxlen=MAX_HISTORY)
_active: dict[str, dict] = {}
_start_time = datetime.now(timezone.utc)


def _normalize_error_code(code: str) -> str:
    code = str(code).strip()
    if not code:
        raise HTTPException(status_code=400, detail="異常代碼不可空白")
    if not code.isdigit():
        raise HTTPException(status_code=400, detail="異常代碼只能使用數字")
    return code.zfill(3)


def _ensure_error_codes_file() -> None:
    if _ERROR_CODES_PATH.exists():
        return
    _ERROR_CODES_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"code": f"{i:03d}", "message": "", "note": ""} for i in range(1, 31)]
    _write_error_codes(rows)


def _read_error_codes() -> list[dict]:
    _ensure_error_codes_file()
    with _ERROR_CODES_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            code = (row.get("code") or "").strip()
            if not code:
                continue
            rows.append({
                "code": _normalize_error_code(code),
                "message": (row.get("message") or "").strip(),
                "note": (row.get("note") or "").strip(),
            })
    return sorted(rows, key=lambda item: item["code"])


def _write_error_codes(rows: list[dict]) -> None:
    _ERROR_CODES_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _ERROR_CODES_PATH.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=_ERROR_CODE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _dedupe_error_codes(rows: list[dict]) -> list[dict]:
    normalized = []
    seen = set()
    for row in rows:
        code = _normalize_error_code(row.get("code", ""))
        if code in seen:
            raise HTTPException(status_code=400, detail=f"異常代碼重複：{code}")
        seen.add(code)
        normalized.append({
            "code": code,
            "message": str(row.get("message", "")).strip(),
            "note": str(row.get("note", "")).strip(),
        })
    return sorted(normalized, key=lambda item: item["code"])


def _to_dict(event: AlarmEvent) -> dict:
    return {
        "alarm_id": event.alarm_id,
        "description": event.description,
        "site_id": event.site_id,
        "site_name": event.site_name,
        "device_tag": event.device_tag,
        "value": event.value,
        "severity": event.severity.value,
        "state": event.state.value,
        "timestamp": event.timestamp_iso,
    }


async def broadcast_alarm(event: AlarmEvent):
    """AlarmEngine callback — updates in-memory state and pushes to all WS clients."""
    payload = _to_dict(event)
    _history.appendleft(payload)

    if event.state == AlarmState.TRIGGERED:
        _active[event.alarm_id] = payload
    elif event.alarm_id in _active:
        del _active[event.alarm_id]

    await _manager.broadcast({"type": "alarm_event", "data": payload})


@dashboard.get("/", response_class=HTMLResponse)
async def index():
    with open(os.path.join(_STATIC_DIR, "index.html"), encoding="utf-8") as f:
        return f.read()


@dashboard.get("/api/status")
async def api_status():
    uptime = int((datetime.now(timezone.utc) - _start_time).total_seconds())
    return {
        "uptime_seconds": uptime,
        "active_alarm_count": len(_active),
        "connected_clients": _manager.client_count,
    }


@dashboard.get("/api/alarms/active")
async def api_active():
    return list(_active.values())


@dashboard.get("/api/alarms/history")
async def api_history(limit: int = 50):
    return list(_history)[:limit]


@dashboard.get("/api/error-codes")
async def api_error_codes():
    return _read_error_codes()


@dashboard.put("/api/error-codes")
async def api_save_error_codes(rows: list[ErrorCodePayload]):
    data = _dedupe_error_codes([row.model_dump() for row in rows])
    _write_error_codes(data)
    return data


@dashboard.post("/api/error-codes")
async def api_add_error_code(payload: ErrorCodePayload):
    rows = _read_error_codes()
    new_row = {
        "code": _normalize_error_code(payload.code),
        "message": payload.message.strip(),
        "note": payload.note.strip(),
    }
    if any(row["code"] == new_row["code"] for row in rows):
        raise HTTPException(status_code=409, detail=f"異常代碼已存在：{new_row['code']}")
    rows.append(new_row)
    rows = _dedupe_error_codes(rows)
    _write_error_codes(rows)
    return new_row


@dashboard.put("/api/error-codes/{code}")
async def api_update_error_code(code: str, payload: ErrorCodePayload):
    target = _normalize_error_code(code)
    rows = _read_error_codes()
    for row in rows:
        if row["code"] == target:
            row["code"] = _normalize_error_code(payload.code)
            row["message"] = payload.message.strip()
            row["note"] = payload.note.strip()
            rows = _dedupe_error_codes(rows)
            _write_error_codes(rows)
            return row
    raise HTTPException(status_code=404, detail=f"找不到異常代碼：{target}")


@dashboard.delete("/api/error-codes/{code}")
async def api_delete_error_code(code: str):
    target = _normalize_error_code(code)
    rows = _read_error_codes()
    next_rows = [row for row in rows if row["code"] != target]
    if len(next_rows) == len(rows):
        raise HTTPException(status_code=404, detail=f"找不到異常代碼：{target}")
    _write_error_codes(next_rows)
    return {"deleted": target}


@dashboard.websocket("/ws/alarms")
async def ws_endpoint(ws: WebSocket):
    await _manager.connect(ws)
    await ws.send_json({
        "type": "init",
        "active": list(_active.values()),
        "history": list(_history)[:20],
    })
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        _manager.disconnect(ws)
