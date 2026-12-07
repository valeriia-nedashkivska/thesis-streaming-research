import asyncio
import logging
import os
import signal

import grpc
from prometheus_client import start_http_server

from shared.generated import benchmark_pb2_grpc
from servers.grpc_server.service import BenchmarkServicer

import psutil
from servers.grpc_server.metrics import CPU_PERCENT, MEMORY_BYTES, THREADS

logger = logging.getLogger(__name__)

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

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
    grpc_port = int(os.getenv("GRPC_PORT", "50051"))
    metrics_port = int(os.getenv("METRICS_PORT", "9101"))

    start_http_server(metrics_port)
    asyncio.create_task(collect_resource_metrics("grpc"))
    logger.info("Prometheus metrics exposed on :%d/metrics", metrics_port)

    server = grpc.aio.server(
        options=[
            ("grpc.so_reuseport", 1),
            ("grpc.max_send_message_length", 64 * 1024 * 1024),
            ("grpc.max_receive_message_length", 64 * 1024 * 1024),
        ]
    )
    benchmark_pb2_grpc.add_BenchmarkServiceServicer_to_server(BenchmarkServicer(), server)
    if os.getenv("TLS", "0") == "1":
        cert = os.getenv("TLS_CERT", os.path.join(REPO, "certs", "cert.pem"))
        key = os.getenv("TLS_KEY", os.path.join(REPO, "certs", "key.pem"))
        with open(key, "rb") as f:
            key_bytes = f.read()
        with open(cert, "rb") as f:
            cert_bytes = f.read()
        creds = grpc.ssl_server_credentials([(key_bytes, cert_bytes)])
        server.add_secure_port(f"[::]:{grpc_port}", creds)
        logger.info("gRPC server listening on :%d (tls=True)", grpc_port)
    else:
        server.add_insecure_port(f"[::]:{grpc_port}")
        logger.info("gRPC server listening on :%d (tls=False)", grpc_port)
    await server.start()

    stop_event = asyncio.Event()

    def _stop(_signum, _frame):
        logger.info("Shutdown signal received")
        stop_event.set()

    try:
        signal.signal(signal.SIGINT, _stop)
        signal.signal(signal.SIGTERM, _stop)
    except (AttributeError, ValueError):
        pass

    await stop_event.wait()
    await server.stop(grace=2.0)
    logger.info("gRPC server stopped")


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(serve())


if __name__ == "__main__":
    main()