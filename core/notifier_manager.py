import importlib
from core.event import AlarmEvent
from utils.logger import logger

# notifiers.yaml key → module name mapping
_MODULE_MAP = {
    'discord': 'discord_notifier',
    'line': 'line_notifier',
    'sms': 'sms_twilio',
}


class NotifierManager:
    def __init__(self, config: dict):
        self._notifiers: dict = {}
        self._load_notifiers(config)

    def _load_notifiers(self, config: dict):
        for name, cfg in config.items():
            if not isinstance(cfg, dict) or not cfg.get('enabled', False):
                continue
            module_name = _MODULE_MAP.get(name, f"{name}_notifier")
            try:
                module = importlib.import_module(f"notifiers.{module_name}")
                notifier_class = next(
                    cls for attr, cls in vars(module).items()
                    if isinstance(cls, type) and attr not in ('BaseNotifier', 'ABC')
                    and hasattr(cls, 'send') and callable(getattr(cls, 'send', None))
                    and attr != 'BaseNotifier'
                )
                self._notifiers[name] = notifier_class(cfg)
                logger.info(f"已載入通知器：{name}")
            except Exception as e:
                logger.error(f"載入通知器 {name} 失敗：{e}")

    async def dispatch(self, event: AlarmEvent):
        targets = event.target_notifiers or list(self._notifiers.keys())
        for name in targets:
            notifier = self._notifiers.get(name)
            if notifier is None:
                logger.warning(f"通知器 {name} 未載入，跳過")
                continue
            try:
                await notifier.send_with_retry(event)
            except Exception as e:
                logger.error(f"通知器 {name} 發送失敗：{e}")
