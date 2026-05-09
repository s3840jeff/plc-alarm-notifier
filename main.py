import asyncio
import importlib
import socket

import uvicorn

from utils.config_loader import load_config
from utils.logger import logger
from core.alarm_engine import AlarmEngine
from core.notifier_manager import NotifierManager
from web.app import dashboard, broadcast_alarm


def _web_port_available(host: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((host, port))
    except OSError:
        return False
    return True


async def _polling_loop(engine: AlarmEngine, interval: int | float, driver) -> None:
    logger.info(f"開始輪詢，間隔 {interval} 秒")
    try:
        while True:
            await engine.poll_once()
            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        pass
    finally:
        driver.disconnect()
        logger.info("輪詢迴圈已停止，PLC 連線已關閉")


async def main():
    site_cfg     = load_config("config/site_config.yaml")
    notifier_cfg = load_config("config/notifiers.yaml")

    web_cfg = site_cfg.get('web', {})
    host    = web_cfg.get('host', '0.0.0.0')
    port    = web_cfg.get('port', 8000)

    if not _web_port_available(host, port):
        logger.critical(
            f"Web 儀表板啟動失敗：{host}:{port} 已被占用。"
            f"請先關閉使用此 Port 的程式，或修改 config/site_config.yaml 的 web.port。"
        )
        logger.info(f"Windows 查詢指令：netstat -ano | findstr :{port}")
        logger.info("找到 PID 後可執行：taskkill /PID <PID> /F")
        return

    driver_module = importlib.import_module(f"drivers.{site_cfg['plc']['driver']}")
    driver_class  = next(
        cls for name, cls in vars(driver_module).items()
        if isinstance(cls, type) and name != 'BaseDriver' and hasattr(cls, 'connect')
    )
    driver = driver_class(site_cfg['plc'])

    if not driver.connect():
        logger.critical("PLC 連線失敗，程式終止")
        return

    notifier_mgr = NotifierManager(notifier_cfg)
    engine = AlarmEngine(driver, site_cfg['alarms'], site_cfg['site'])
    engine.on_event(notifier_mgr.dispatch)
    engine.on_event(broadcast_alarm)     # WebSocket 廣播

    uv_config = uvicorn.Config(dashboard, host=host, port=port, log_level="warning")
    server    = uvicorn.Server(uv_config)

    logger.info(f"儀表板啟動於 http://{host}:{port}")

    interval = site_cfg['plc']['poll_interval']
    try:
        await asyncio.gather(
            server.serve(),
            _polling_loop(engine, interval, driver),
        )
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("收到中斷訊號，程式結束")
    finally:
        server.should_exit = True


if __name__ == "__main__":
    asyncio.run(main())
