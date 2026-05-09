import asyncio
from abc import ABC, abstractmethod
from core.event import AlarmEvent
from utils.logger import logger


class BaseNotifier(ABC):
    """所有通知管道必須繼承此類別。"""

    def __init__(self, config: dict):
        self._config = config

    @abstractmethod
    async def send(self, event: AlarmEvent) -> bool:
        """發送通知，成功回傳 True。"""
        ...

    async def send_with_retry(self, event: AlarmEvent, max_retry: int = 3) -> bool:
        """帶指數退避的重試包裝器。"""
        for attempt in range(max_retry):
            try:
                success = await self.send(event)
                if success:
                    return True
            except Exception as e:
                logger.warning(f"{self.__class__.__name__} 第 {attempt + 1} 次失敗：{e}")
            await asyncio.sleep(2 ** attempt)
        logger.error(f"{self.__class__.__name__} 達到最大重試次數，放棄此通知")
        return False
