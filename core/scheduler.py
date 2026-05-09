import asyncio
from typing import Callable, Awaitable
from utils.logger import logger


class AsyncScheduler:
    """定期執行非同步任務的排程器。"""

    def __init__(self, interval: float, task: Callable[[], Awaitable[None]]):
        self._interval = interval
        self._task = task
        self._running = False

    async def run(self):
        self._running = True
        logger.info(f"排程器啟動，間隔 {self._interval} 秒")
        while self._running:
            try:
                await self._task()
            except Exception as e:
                logger.error(f"排程任務執行失敗：{e}")
            await asyncio.sleep(self._interval)

    def stop(self):
        self._running = False
        logger.info("排程器已停止")
