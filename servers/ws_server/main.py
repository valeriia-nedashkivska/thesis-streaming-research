import asyncio
import logging
import os
import signal
import ssl

import websockets
from prometheus_client import start_http_server

from servers.ws_server.handlers import dispatch

import psutil
from servers.ws_server.metrics import CPU_PERCENT, MEMORY_BYTES, THREADS

logger = logging.getLogger(__name__)

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def build_ssl_context():
    if os.getenv("TLS", "0") != "1":
        return None
    cert = os.getenv("TLS_CERT", os.path.join(REPO, "certs", "cert.pem"))
    key = os.getenv("TLS_KEY", os.path.join(REPO, "certs", "key.pem"))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    return ctx

async def collect_resource_metrics(method: str, interval: float = 1.0) -> None:
    process = psutil.Process()
    process.cpu_percent(interval=None)  # «прайм» лічильника
    while True:
        try:
            CPU_PERCENT.labels(method=method).set(process.cpu_percent(interval=None))
            MEMORY_BYTES.labels(method=method).set(process.memory_info().rss)
            THREADS.labels(method=method).set(process.num_threads())
        except psutil.Error:
            pass
        await asyncio.sleep(interval)

async def serve() -> None:
    ws_port = int(os.getenv("WS_PORT", "8080"))
    metrics_port = int(os.getenv("METRICS_PORT", "9102"))
    max_size = int(os.getenv("WS_MAX_MESSAGE_SIZE", str(64 * 1024 * 1024)))

    start_http_server(metrics_port)
    asyncio.create_task(collect_resource_metrics("websocket"))
    logger.info("Prometheus metrics exposed on :%d/metrics", metrics_port)

    stop_event = asyncio.Event()

    def _stop(_signum, _frame):
        logger.info("Shutdown signal received")
        stop_event.set()

    try:
        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
    except (AttributeError, ValueError):
        pass

    ssl_context = build_ssl_context()
    async with websockets.serve(
        dispatch,
        host="0.0.0.0",
        port=ws_port,
        max_size=max_size,
        ping_interval=20,
        ping_timeout=20,
        ssl=ssl_context,
    ):
        logger.info("WebSocket server listening on :%d (tls=%s)", ws_port, ssl_context is not None)
        await stop_event.wait()

    logger.info("WebSocket server stopped")


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(serve())


if __name__ == "__main__":
    main()