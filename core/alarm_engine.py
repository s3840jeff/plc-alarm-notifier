import asyncio
import csv
import inspect
from pathlib import Path
from typing import Callable
from core.event import AlarmEvent, AlarmState, Severity
from drivers.base_driver import BaseDriver
from utils.logger import logger


class AlarmEngine:
    """
    輪詢 PLC 點位，依規則判斷是否觸發警報。
    採用狀態機設計，每次警報只發送一次通知。
    """

    OPERATORS = {
        'eq':  lambda a, b: a == b,
        'ne':  lambda a, b: a != b,
        'gt':  lambda a, b: a >  b,
        'lt':  lambda a, b: a <  b,
        'gte': lambda a, b: a >= b,
        'lte': lambda a, b: a <= b,
    }

    def __init__(self, driver: BaseDriver, alarm_configs: list, site_config: dict):
        self._driver = driver
        self._configs = alarm_configs
        self._site = site_config
        self._active: dict[str, bool] = {c['id']: False for c in alarm_configs}
        self._active_values: dict[str, int | float | None] = {c['id']: None for c in alarm_configs}
        self._on_event_callbacks: list[Callable] = []

    def on_event(self, callback: Callable[[AlarmEvent], None]):
        self._on_event_callbacks.append(callback)

    async def poll_once(self):
        for cfg in self._configs:
            try:
                dv = self._driver.read_device(cfg['device'], cfg['address'])
                self._evaluate(cfg, dv.value)
            except Exception as e:
                logger.warning(f"讀取 {cfg['device']}{cfg['address']} 失敗：{e}")

    def _evaluate(self, cfg: dict, value: int | float):
        alarm_id = cfg['id']
        is_triggered = self._check(value, cfg['trigger_condition'])
        is_recovered = self._check(value, cfg['recover_condition'])

        if is_triggered and (
            not self._active[alarm_id]
            or cfg.get('fire_on_value_change', False) and self._active_values[alarm_id] != value
        ):
            self._active[alarm_id] = True
            self._active_values[alarm_id] = value
            self._write_handshake_ack(cfg, AlarmState.TRIGGERED)
            self._fire_event(cfg, value, AlarmState.TRIGGERED)
        elif is_recovered and self._active[alarm_id]:
            self._active[alarm_id] = False
            self._active_values[alarm_id] = None
            self._write_handshake_ack(cfg, AlarmState.RECOVERED)
            self._fire_event(cfg, value, AlarmState.RECOVERED)

    def _check(self, value, condition: dict) -> bool:
        op = self.OPERATORS.get(condition['operator'])
        return op(value, condition['value']) if op else False

    def _fire_event(self, cfg: dict, value, state: AlarmState):
        alarm_id, description = self._event_identity(cfg, value, state)
        event = AlarmEvent(
            alarm_id=alarm_id,
            description=description,
            site_id=self._site['id'],
            site_name=self._site['name'],
            device=cfg['device'],
            address=cfg['address'],
            value=value,
            severity=Severity(cfg.get('severity', 'warning')),
            state=state,
            target_notifiers=cfg.get('notifiers', []),
        )
        logger.info(f"AlarmEvent [{state}] {alarm_id} | {cfg['device']}{cfg['address']} = {value}")
        for cb in self._on_event_callbacks:
            if inspect.iscoroutinefunction(cb):
                asyncio.create_task(cb(event))
            else:
                cb(event)

    def _event_identity(self, cfg: dict, value, state: AlarmState) -> tuple[str, str]:
        error_codes = cfg.get('error_codes')
        if not error_codes:
            return cfg['id'], cfg['description']

        code = self._format_error_code(value, error_codes.get('width', 3))
        prefix = error_codes.get('alarm_id_prefix', 'ERR')
        alarm_id = f"{prefix}-{code}"

        if state == AlarmState.RECOVERED:
            return alarm_id, f"{cfg['description']} 已解除"

        details = self._lookup_error_code(error_codes.get('path', 'config/error_codes.csv'), code)
        if not details:
            return alarm_id, f"未定義異常碼 {code}"

        message = details.get('message') or f"未定義異常碼 {code}"
        note = details.get('note') or ""
        description = f"{message}｜{note}" if note else message
        return alarm_id, description

    def _format_error_code(self, value, width: int) -> str:
        try:
            return str(int(value)).zfill(width)
        except (TypeError, ValueError):
            return str(value).strip()

    def _lookup_error_code(self, path: str, code: str) -> dict | None:
        csv_path = Path(path)
        if not csv_path.is_absolute():
            csv_path = Path.cwd() / csv_path
        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    if str(row.get("code", "")).strip().zfill(len(code)) == code:
                        return row
        except FileNotFoundError:
            logger.warning(f"Error code file not found: {csv_path}")
        except Exception as e:
            logger.warning(f"Failed to read error code file {csv_path}: {e}")
        return None

    def _write_handshake_ack(self, cfg: dict, state: AlarmState) -> None:
        handshake = cfg.get('handshake', {})
        if not handshake.get('enabled', False):
            return

        ack_device = handshake['ack_device']
        ack_address = handshake['ack_address']
        ack_value = (
            handshake.get('trigger_ack_value', 1)
            if state == AlarmState.TRIGGERED
            else handshake.get('recover_ack_value', 0)
        )

        try:
            self._driver.write_device(ack_device, ack_address, ack_value)
            logger.info(
                f"Handshake ACK [{state}] {cfg['id']} | "
                f"{ack_device}{ack_address} = {ack_value}"
            )
        except NotImplementedError:
            logger.warning(f"PLC driver does not support handshake ACK writes: {cfg['id']}")
        except Exception as e:
            logger.warning(f"Handshake ACK write failed for {cfg['id']}: {e}")
