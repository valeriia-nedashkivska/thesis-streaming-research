import asyncio
import logging
import time

from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.h3.connection import H3Connection
from aioquic.h3.events import HeadersReceived, WebTransportStreamDataReceived
from aioquic.quic.events import ProtocolNegotiated, QuicEvent

from shared.generated import benchmark_pb2
from servers.wt_server.metrics import (
    MSG_COUNTER, PAYLOAD_BYTES, PROCESSING_TIME, ACTIVE_STREAMS,
)

logger = logging.getLogger(__name__)

SCENARIO_BY_PATH = {
    "/echo": "echo",
    "/server-stream": "server_stream",
    "/bi-stream": "bidirectional",
}


def now_ns() -> int:
    return time.time_ns()


def frame(data: bytes) -> bytes:
    return len(data).to_bytes(4, "big") + data


def take_frame(buf: bytearray):
    if len(buf) < 4:
        return None
    length = int.from_bytes(buf[:4], "big")
    if len(buf) < 4 + length:
        return None
    payload = bytes(buf[4:4 + length])
    del buf[:4 + length]
    return payload


class WTServerProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._http: H3Connection | None = None
        self._sessions: dict[int, str] = {}
        self._buffers: dict[int, bytearray] = {}
        self._stream_started: set[int] = set()

    def quic_event_received(self, event: QuicEvent) -> None:
        if isinstance(event, ProtocolNegotiated) and event.alpn_protocol.startswith("h3"):
            self._http = H3Connection(self._quic, enable_webtransport=True)
        if self._http is not None:
            for h3_event in self._http.handle_event(event):
                self._on_h3_event(h3_event)

    def _on_h3_event(self, event) -> None:
        if isinstance(event, HeadersReceived):
            self._on_headers(event)
        elif isinstance(event, WebTransportStreamDataReceived):
            self._on_stream_data(event)

    def _on_headers(self, event: HeadersReceived) -> None:
        headers = dict(event.headers)
        if headers.get(b":method") != b"CONNECT" or headers.get(b":protocol") != b"webtransport":
            return
        path = headers.get(b":path", b"").decode()
        scenario = SCENARIO_BY_PATH.get(path)
        if scenario is None:
            self._http.send_headers(event.stream_id, [(b":status", b"404")], end_stream=True)
            self.transmit()
            return
        self._sessions[event.stream_id] = scenario
        self._http.send_headers(
            event.stream_id,
            [(b":status", b"200"), (b"sec-webtransport-http3-draft", b"draft02")],
        )
        ACTIVE_STREAMS.labels(method="webtransport", rpc=scenario, event="opened").inc()
        self.transmit()

    def _on_stream_data(self, event: WebTransportStreamDataReceived) -> None:
        scenario = self._sessions.get(event.session_id)
        if scenario is None:
            return
        buf = self._buffers.setdefault(event.stream_id, bytearray())
        buf += event.data

        if scenario == "server_stream":
            if event.stream_id in self._stream_started:
                return
            payload = take_frame(buf)
            if payload is None:
                return
            self._stream_started.add(event.stream_id)
            req = benchmark_pb2.StreamRequest()
            req.ParseFromString(payload)
            asyncio.ensure_future(self._push_stream(event.stream_id, req))
            return

        rpc = "echo" if scenario == "echo" else "bi_stream"
        while True:
            payload = take_frame(buf)
            if payload is None:
                break
            with PROCESSING_TIME.labels(method="webtransport", rpc=rpc).time():
                msg = benchmark_pb2.BenchmarkMessage()
                msg.ParseFromString(payload)
                ack = benchmark_pb2.BenchmarkAck(
                    seq=msg.seq,
                    client_ts=msg.client_ts,
                    server_ts=now_ns(),
                    payload=msg.payload,
                )
                self._quic.send_stream_data(event.stream_id, frame(ack.SerializeToString()))
            MSG_COUNTER.labels(method="webtransport", rpc=rpc).inc()
            PAYLOAD_BYTES.labels(method="webtransport", rpc=rpc).inc(len(msg.payload))
        self.transmit()

    async def _push_stream(self, stream_id: int, req: benchmark_pb2.StreamRequest) -> None:
        interval = 1.0 / max(req.frequency_hz, 1)
        payload = b"x" * max(req.payload_size, 0)
        count = max(req.count, 1)
        for seq in range(count):
            with PROCESSING_TIME.labels(method="webtransport", rpc="server_stream").time():
                ack = benchmark_pb2.BenchmarkAck(
                    seq=seq, client_ts=0, server_ts=now_ns(), payload=payload,
                )
                self._quic.send_stream_data(stream_id, frame(ack.SerializeToString()))
            self.transmit()
            MSG_COUNTER.labels(method="webtransport", rpc="server_stream").inc()
            PAYLOAD_BYTES.labels(method="webtransport", rpc="server_stream").inc(len(payload))
            await asyncio.sleep(interval)
