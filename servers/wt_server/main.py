import asyncio
import logging
import os
import sys

import psutil
from aioquic.asyncio import serve
from aioquic.h3.connection import H3_ALPN
from aioquic.quic.configuration import QuicConfiguration
from prometheus_client import start_http_server

from servers.wt_server.protocol import WTServerProtocol
from servers.wt_server.metrics import CPU_PERCENT, MEMORY_BYTES, THREADS

logger = logging.getLogger(__name__)

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def collect_resource_metrics(method: str, interval: float = 1.0) -> None:
    process = psutil.Process()
    process.cpu_percent(interval=None)
    while True:
        try:
            CPU_PERCENT.labels(method=method).set(process.cpu_percent(interval=None))
            MEMORY_BYTES.labels(method=method).set(process.memory_info().rss)
            THREADS.labels(method=method).set(process.num_threads())
        except psutil.Error:
            pass
        await asyncio.sleep(interval)


async def serve_wt() -> None:
    port = int(os.getenv("WT_PORT", "4433"))
    metrics_port = int(os.getenv("METRICS_PORT", "9103"))
    cert = os.getenv("TLS_CERT", os.path.join(REPO, "certs", "cert.pem"))
    key = os.getenv("TLS_KEY", os.path.join(REPO, "certs", "key.pem"))

    config = QuicConfiguration(
        alpn_protocols=H3_ALPN,
        is_client=False,
        max_datagram_frame_size=65536,
        max_data=256 * 1024 * 1024,
        max_stream_data=256 * 1024 * 1024,
        congestion_control_algorithm="cubic",
    )
    config.load_cert_chain(cert, key)

    start_http_server(metrics_port)
    asyncio.create_task(collect_resource_metrics("webtransport"))
    logger.info("Prometheus metrics exposed on :%d/metrics", metrics_port)

    await serve(
        host="0.0.0.0",
        port=port,
        configuration=config,
        create_protocol=WTServerProtocol,
    )
    logger.info("WebTransport (QUIC/HTTP-3) server listening on UDP :%d", port)
    await asyncio.Future()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(serve_wt())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
