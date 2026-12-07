import asyncio
import time
import logging
from shared.generated import benchmark_pb2, benchmark_pb2_grpc
from servers.grpc_server.metrics import (
    MSG_COUNTER, PAYLOAD_BYTES, PROCESSING_TIME, ACTIVE_STREAMS,
)

logger = logging.getLogger(__name__)


def now_ns() -> int:
    return time.time_ns()


class BenchmarkServicer(benchmark_pb2_grpc.BenchmarkServiceServicer):

    async def Echo(self, request: benchmark_pb2.BenchmarkMessage, context):
        with PROCESSING_TIME.labels(method="grpc", rpc="echo").time():
            MSG_COUNTER.labels(method="grpc", rpc="echo").inc()
            PAYLOAD_BYTES.labels(method="grpc", rpc="echo").inc(len(request.payload))
            return benchmark_pb2.BenchmarkAck(
                seq=request.seq,
                client_ts=request.client_ts,
                server_ts=now_ns(),
                payload=request.payload,
            )

    async def ServerStream(self, request: benchmark_pb2.StreamRequest, context):
        ACTIVE_STREAMS.labels(method="grpc", rpc="server_stream", event="opened").inc()
        try:
            interval = 1.0 / max(request.frequency_hz, 1)
            payload = b"x" * max(request.payload_size, 0)
            count = max(request.count, 1)

            for seq in range(count):
                if context.cancelled():
                    break
                with PROCESSING_TIME.labels(method="grpc", rpc="server_stream").time():
                    ack = benchmark_pb2.BenchmarkAck(
                        seq=seq,
                        client_ts=0,
                        server_ts=now_ns(),
                        payload=payload,
                    )
                yield ack
                MSG_COUNTER.labels(method="grpc", rpc="server_stream").inc()
                PAYLOAD_BYTES.labels(method="grpc", rpc="server_stream").inc(len(payload))
                await asyncio.sleep(interval)
        finally:
            ACTIVE_STREAMS.labels(method="grpc", rpc="server_stream", event="closed").inc()

    async def BiStream(self, request_iterator, context):
        ACTIVE_STREAMS.labels(method="grpc", rpc="bi_stream", event="opened").inc()
        try:
            async for request in request_iterator:
                with PROCESSING_TIME.labels(method="grpc", rpc="bi_stream").time():
                    ack = benchmark_pb2.BenchmarkAck(
                        seq=request.seq,
                        client_ts=request.client_ts,
                        server_ts=now_ns(),
                        payload=request.payload,
                    )
                MSG_COUNTER.labels(method="grpc", rpc="bi_stream").inc()
                PAYLOAD_BYTES.labels(method="grpc", rpc="bi_stream").inc(len(request.payload))
                yield ack
        finally:
            ACTIVE_STREAMS.labels(method="grpc", rpc="bi_stream", event="closed").inc()