import asyncio
import inspect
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

        if is_triggered and not self._active[alarm_id]:
            self._active[alarm_id] = True
            self._write_handshake_ack(cfg, AlarmState.TRIGGERED)
            self._fire_event(cfg, value, AlarmState.TRIGGERED)
        elif is_recovered and self._active[alarm_id]:
            self._active[alarm_id] = False
            self._write_handshake_ack(cfg, AlarmState.RECOVERED)
            self._fire_event(cfg, value, AlarmState.RECOVERED)

    def _check(self, value, condition: dict) -> bool:
        op = self.OPERATORS.get(condition['operator'])
        return op(value, condition['value']) if op else False

    def _fire_event(self, cfg: dict, value, state: AlarmState):
        event = AlarmEvent(
            alarm_id=cfg['id'],
            description=cfg['description'],
            site_id=self._site['id'],
            site_name=self._site['name'],
            device=cfg['device'],
            address=cfg['address'],
            value=value,
            severity=Severity(cfg.get('severity', 'warning')),
            state=state,
            target_notifiers=cfg.get('notifiers', []),
        )
        logger.info(f"AlarmEvent [{state}] {cfg['id']} | {cfg['device']}{cfg['address']} = {value}")
        for cb in self._on_event_callbacks:
            if inspect.iscoroutinefunction(cb):
                asyncio.create_task(cb(event))
            else:
                cb(event)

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
