import aiohttp
from base64 import b64encode
from core.event import AlarmEvent, AlarmState
from .base_notifier import BaseNotifier
from utils.logger import logger


class TwilioSMSNotifier(BaseNotifier):

    async def send(self, event: AlarmEvent) -> bool:
        emoji = "🚨" if event.state == AlarmState.TRIGGERED else "✅"
        body = (
            f"{emoji}[{event.state.upper()}] {event.alarm_id} "
            f"站點:{event.site_name} 點位:{event.device_tag}={event.value}"
        )
        credentials = b64encode(
            f"{self._config['account_sid']}:{self._config['auth_token']}".encode()
        ).decode()
        headers = {"Authorization": f"Basic {credentials}"}
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self._config['account_sid']}/Messages.json"

        results = []
        async with aiohttp.ClientSession() as session:
            for to_number in self._config.get('to_numbers', []):
                data = {
                    "From": self._config['from_number'],
                    "To": to_number,
                    "Body": body,
                }
                async with session.post(url, data=data, headers=headers) as r:
                    if r.status in (200, 201):
                        logger.info(f"SMS 發送成功：{to_number} | {event.alarm_id}")
                        results.append(True)
                    else:
                        resp_body = await r.text()
                        logger.warning(f"SMS 發送失敗 {to_number}：HTTP {r.status} {resp_body}")
                        results.append(False)
        return all(results)
