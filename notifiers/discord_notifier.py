import aiohttp
from core.event import AlarmEvent, AlarmState, Severity
from .base_notifier import BaseNotifier
from utils.logger import logger

SEVERITY_COLOR = {
    Severity.CRITICAL: 0xFF0000,
    Severity.WARNING:  0xFFAA00,
    Severity.INFO:     0x00AAFF,
}

STATE_EMOJI = {
    AlarmState.TRIGGERED: "🚨",
    AlarmState.RECOVERED: "✅",
}


class DiscordNotifier(BaseNotifier):

    async def send(self, event: AlarmEvent) -> bool:
        emoji = STATE_EMOJI[event.state]
        color = SEVERITY_COLOR[event.severity] if event.state == AlarmState.TRIGGERED else 0x00CC66

        mention = ""
        if event.state == AlarmState.TRIGGERED and self._config.get('mention_role_id'):
            mention = f"<@&{self._config['mention_role_id']}>"

        payload = {
            "content": mention or None,
            "embeds": [{
                "title": f"{emoji} [{event.state.upper()}] {event.alarm_id}",
                "description": event.description,
                "color": color,
                "fields": [
                    {"name": "📍 站點",   "value": event.site_name,   "inline": True},
                    {"name": "🔌 點位",   "value": event.device_tag,  "inline": True},
                    {"name": "📊 當前值", "value": str(event.value),  "inline": True},
                    {"name": "⚠️ 等級",  "value": event.severity,    "inline": True},
                ],
                "footer": {"text": f"Site ID: {event.site_id}"},
                "timestamp": event.timestamp_iso,
            }]
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(self._config['webhook_url'], json=payload) as r:
                if r.status == 204:
                    logger.info(f"Discord 通知成功：{event.alarm_id}")
                    return True
                logger.warning(f"Discord 回傳 HTTP {r.status}")
                return False
