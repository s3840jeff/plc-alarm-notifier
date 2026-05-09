import aiohttp
from core.event import AlarmEvent, AlarmState
from .base_notifier import BaseNotifier
from utils.logger import logger

LINE_API_URL = "https://api.line.me/v2/bot/message/push"


class LineNotifier(BaseNotifier):

    async def send(self, event: AlarmEvent) -> bool:
        emoji = "🚨" if event.state == AlarmState.TRIGGERED else "✅"
        text = (
            f"{emoji} [{event.state.upper()}] {event.alarm_id}\n"
            f"站點：{event.site_name}\n"
            f"說明：{event.description}\n"
            f"點位：{event.device_tag}　值：{event.value}\n"
            f"等級：{event.severity}\n"
            f"時間：{event.timestamp_iso}"
        )
        payload = {
            "to": self._config['to'],
            "messages": [{"type": "text", "text": text}],
        }
        headers = {
            "Authorization": f"Bearer {self._config['channel_access_token']}",
            "Content-Type": "application/json",
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(LINE_API_URL, json=payload, headers=headers) as r:
                if r.status == 200:
                    logger.info(f"LINE 通知成功：{event.alarm_id}")
                    return True
                body = await r.text()
                logger.warning(f"LINE 回傳 HTTP {r.status}：{body}")
                return False
