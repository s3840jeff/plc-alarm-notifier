import os
from collections import deque
from datetime import datetime, timezone

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from core.event import AlarmEvent, AlarmState
from utils.logger import logger

_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

dashboard = FastAPI(title="PLC Alarm Dashboard")
dashboard.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")

MAX_HISTORY = 100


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
