import asyncio

from aioquic.asyncio.protocol import QuicConnectionProtocol
from aioquic.h3.connection import FrameType, H3Connection
from aioquic.h3.events import HeadersReceived, WebTransportStreamDataReceived
from aioquic.quic.events import ProtocolNegotiated, QuicEvent


def frame(data: bytes) -> bytes:
    return len(data).to_bytes(4, "big") + data


class WTClientProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._http: H3Connection | None = None
        self._session_id: int | None = None
        self._session_ready = asyncio.Event()
        self._session_ok = False
        self._queues: dict[int, asyncio.Queue] = {}
        self._buffers: dict[int, bytearray] = {}

    def quic_event_received(self, event: QuicEvent) -> None:
        if isinstance(event, ProtocolNegotiated):
            self._http = H3Connection(self._quic, enable_webtransport=True)
        if self._http is not None:
            for h3_event in self._http.handle_event(event):
                self._on_h3_event(h3_event)

    def _on_h3_event(self, event) -> None:
        if isinstance(event, HeadersReceived) and event.stream_id == self._session_id:
            status = dict(event.headers).get(b":status")
            self._session_ok = status == b"200"
            self._session_ready.set()
        elif isinstance(event, WebTransportStreamDataReceived):
            buf = self._buffers.setdefault(event.stream_id, bytearray())
            queue = self._queues.setdefault(event.stream_id, asyncio.Queue())
            buf += event.data
            while len(buf) >= 4:
                length = int.from_bytes(buf[:4], "big")
                if len(buf) < 4 + length:
                    break
                payload = bytes(buf[4:4 + length])
                del buf[:4 + length]
                queue.put_nowait(payload)

    def open_session(self, path: str, authority: str) -> None:
        self._session_id = self._quic.get_next_available_stream_id()
        self._http.send_headers(
            self._session_id,
            [
                (b":method", b"CONNECT"),
                (b":protocol", b"webtransport"),
                (b":scheme", b"https"),
                (b":authority", authority.encode()),
                (b":path", path.encode()),
                (b"sec-webtransport-http3-draft", b"draft02"),
            ],
        )
        self.transmit()

    def open_stream(self) -> int:
        stream_id = self._http.create_webtransport_stream(self._session_id)
        with self._http._get_or_create_stream(stream_id) as h3_stream:
            h3_stream.frame_type = FrameType.WEBTRANSPORT_STREAM
            h3_stream.session_id = self._session_id
        self._queues.setdefault(stream_id, asyncio.Queue())
        self._buffers.setdefault(stream_id, bytearray())
        return stream_id

    def send_frame(self, stream_id: int, data: bytes) -> None:
        self._quic.send_stream_data(stream_id, frame(data))
        self.transmit()

    async def recv_frame(self, stream_id: int, timeout: float) -> bytes:
        queue = self._queues.setdefault(stream_id, asyncio.Queue())
        return await asyncio.wait_for(queue.get(), timeout)
