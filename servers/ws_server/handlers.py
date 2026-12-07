import asyncio
import logging
import time

import websockets
from websockets.asyncio.server import ServerConnection

from shared.generated import benchmark_pb2
from servers.ws_server.metrics import (
    MSG_COUNTER, PAYLOAD_BYTES, PROCESSING_TIME, ACTIVE_STREAMS,
)

logger = logging.getLogger(__name__)


def now_ns() -> int:
    return time.time_ns()


async def handle_echo(ws: ServerConnection) -> None:
    """Echo: клієнт повторно надсилає BenchmarkMessage, сервер відповідає BenchmarkAck."""
    async for raw in ws:
        if isinstance(raw, str):
            continue
        with PROCESSING_TIME.labels(method="websocket", rpc="echo").time():
            msg = benchmark_pb2.BenchmarkMessage()
            msg.ParseFromString(raw)
            ack = benchmark_pb2.BenchmarkAck(
                seq=msg.seq,
                client_ts=msg.client_ts,
                server_ts=now_ns(),
                payload=msg.payload,
            )
            await ws.send(ack.SerializeToString())
        MSG_COUNTER.labels(method="websocket", rpc="echo").inc()
        PAYLOAD_BYTES.labels(method="websocket", rpc="echo").inc(len(msg.payload))


async def handle_server_stream(ws: ServerConnection) -> None:
    """Server streaming: клієнт надсилає StreamRequest, сервер пушить count повідомлень."""
    ACTIVE_STREAMS.labels(method="websocket", rpc="server_stream", event="opened").inc()
    try:
        raw = await ws.recv()
        if isinstance(raw, str):
            await ws.close(code=1003, reason="binary expected")
            return

        req = benchmark_pb2.StreamRequest()
        req.ParseFromString(raw)

        interval = 1.0 / max(req.frequency_hz, 1)
        payload = b"x" * max(req.payload_size, 0)
        count = max(req.count, 1)

        for seq in range(count):
            with PROCESSING_TIME.labels(method="websocket", rpc="server_stream").time():
                ack = benchmark_pb2.BenchmarkAck(
                    seq=seq,
                    client_ts=0,
                    server_ts=now_ns(),
                    payload=payload,
                )
                await ws.send(ack.SerializeToString())
            MSG_COUNTER.labels(method="websocket", rpc="server_stream").inc()
            PAYLOAD_BYTES.labels(method="websocket", rpc="server_stream").inc(len(payload))
            await asyncio.sleep(interval)
    finally:
        ACTIVE_STREAMS.labels(method="websocket", rpc="server_stream", event="closed").inc()


async def handle_bi_stream(ws: ServerConnection) -> None:
    """Bidirectional: клієнт і сервер обмінюються повідомленнями незалежно."""
    ACTIVE_STREAMS.labels(method="websocket", rpc="bi_stream", event="opened").inc()
    try:
        async for raw in ws:
            if isinstance(raw, str):
                continue
            with PROCESSING_TIME.labels(method="websocket", rpc="bi_stream").time():
                msg = benchmark_pb2.BenchmarkMessage()
                msg.ParseFromString(raw)
                ack = benchmark_pb2.BenchmarkAck(
                    seq=msg.seq,
                    client_ts=msg.client_ts,
                    server_ts=now_ns(),
                    payload=msg.payload,
                )
                await ws.send(ack.SerializeToString())
            MSG_COUNTER.labels(method="websocket", rpc="bi_stream").inc()
            PAYLOAD_BYTES.labels(method="websocket", rpc="bi_stream").inc(len(msg.payload))
    finally:
        ACTIVE_STREAMS.labels(method="websocket", rpc="bi_stream", event="closed").inc()


ROUTES = {
    "/echo": handle_echo,
    "/server-stream": handle_server_stream,
    "/bi-stream": handle_bi_stream,
}


async def dispatch(ws: ServerConnection) -> None:
    req = getattr(ws, "request", None)
    path = req.path if req is not None else getattr(ws, "path", "/")
    handler = ROUTES.get(path)
    if handler is None:
        logger.warning("Unknown path: %s", path)
        await ws.close(code=1008, reason=f"Unknown path: {path}")
        return

    logger.debug("Connection on %s from %s", path, ws.remote_address)
    try:
        await handler(ws)
    except websockets.exceptions.ConnectionClosedOK:
        pass
    except websockets.exceptions.ConnectionClosedError as e:
        logger.debug("Connection closed: %s", e)