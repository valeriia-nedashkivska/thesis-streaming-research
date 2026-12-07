import asyncio
import ssl
import time

import grpc
import websockets

from aioquic.asyncio import connect
from aioquic.h3.connection import H3_ALPN
from aioquic.quic.configuration import QuicConfiguration

from loadgen.wt_client import WTClientProtocol
from shared.generated import benchmark_pb2, benchmark_pb2_grpc

TLS_NAME = "benchmark.local"


def now_ns() -> int:
    return time.time_ns()


def _ws_ssl_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class GrpcClient:
    def __init__(self, target: str, tls: bool = False, ca_cert: str | None = None, stub=None):
        self.target = target
        self.tls = tls
        self.ca_cert = ca_cert
        self.channel = None
        self.stub = stub
        self._shared = stub is not None

    async def __aenter__(self):
        if self.stub is None:
            options = [
                ("grpc.max_send_message_length", 64 * 1024 * 1024),
                ("grpc.max_receive_message_length", 64 * 1024 * 1024),
            ]
            if self.tls:
                with open(self.ca_cert, "rb") as f:
                    ca_bytes = f.read()
                creds = grpc.ssl_channel_credentials(root_certificates=ca_bytes)
                options.append(("grpc.ssl_target_name_override", TLS_NAME))
                self.channel = grpc.aio.secure_channel(self.target, creds, options=options)
            else:
                self.channel = grpc.aio.insecure_channel(self.target, options=options)
            self.stub = benchmark_pb2_grpc.BenchmarkServiceStub(self.channel)
        return self

    async def __aexit__(self, *_):
        if self.channel is not None:
            await self.channel.close()

    async def echo(self, seq: int, payload: bytes, timeout: float):
        t_send = now_ns()
        try:
            msg = benchmark_pb2.BenchmarkMessage(seq=seq, client_ts=t_send, payload=payload)
            await asyncio.wait_for(self.stub.Echo(msg), timeout=timeout)
            t_recv = now_ns()
            return t_send, t_recv, t_recv - t_send, True, ""
        except asyncio.TimeoutError:
            return t_send, 0, 0, False, "timeout"
        except Exception as e:
            return t_send, 0, 0, False, f"err:{type(e).__name__}"


class WsClient:
    def __init__(self, target: str, path: str, tls: bool = False):
        self.target = target
        self.path = path
        self.tls = tls
        self.ws = None

    async def __aenter__(self):
        scheme = "wss" if self.tls else "ws"
        url = f"{scheme}://{self.target}{self.path}"
        kwargs = dict(max_size=64 * 1024 * 1024, open_timeout=10)
        if self.tls:
            kwargs["ssl"] = _ws_ssl_context()
        self.ws = await websockets.connect(url, **kwargs)
        return self

    async def __aexit__(self, *_):
        if self.ws:
            await self.ws.close()

    async def echo(self, seq: int, payload: bytes, timeout: float):
        t_send = now_ns()
        try:
            msg = benchmark_pb2.BenchmarkMessage(seq=seq, client_ts=t_send, payload=payload)
            await self.ws.send(msg.SerializeToString())
            await asyncio.wait_for(self.ws.recv(), timeout=timeout)
            t_recv = now_ns()
            return t_send, t_recv, t_recv - t_send, True, ""
        except asyncio.TimeoutError:
            return t_send, 0, 0, False, "timeout"
        except Exception as e:
            return t_send, 0, 0, False, f"err:{type(e).__name__}"


class WebTransportClient:
    def __init__(self, target: str, path: str):
        host, port = target.rsplit(":", 1)
        self.host = host
        self.port = int(port)
        self.path = path
        self._cm = None
        self._proto: WTClientProtocol | None = None
        self.stream_id: int | None = None

    async def __aenter__(self):
        config = QuicConfiguration(
            alpn_protocols=H3_ALPN,
            is_client=True,
            max_datagram_frame_size=65536,
            max_data=256 * 1024 * 1024,
            max_stream_data=256 * 1024 * 1024,
            congestion_control_algorithm="cubic",
        )
        config.verify_mode = ssl.CERT_NONE
        self._cm = connect(
            self.host, self.port, configuration=config, create_protocol=WTClientProtocol,
        )
        self._proto = await self._cm.__aenter__()
        await self._proto.wait_connected()
        self._proto.open_session(self.path, f"{self.host}:{self.port}")
        await asyncio.wait_for(self._proto._session_ready.wait(), 10)
        if not self._proto._session_ok:
            raise RuntimeError("WebTransport session rejected")
        self.stream_id = self._proto.open_stream()
        return self

    async def __aexit__(self, *args):
        try:
            await self._cm.__aexit__(*args)
        except Exception:
            pass

    async def send(self, data: bytes) -> None:
        self._proto.send_frame(self.stream_id, data)

    async def recv(self, timeout: float) -> bytes:
        return await self._proto.recv_frame(self.stream_id, timeout)

    async def echo(self, seq: int, payload: bytes, timeout: float):
        t_send = now_ns()
        try:
            msg = benchmark_pb2.BenchmarkMessage(seq=seq, client_ts=t_send, payload=payload)
            await self.send(msg.SerializeToString())
            await self.recv(timeout)
            t_recv = now_ns()
            return t_send, t_recv, t_recv - t_send, True, ""
        except asyncio.TimeoutError:
            return t_send, 0, 0, False, "timeout"
        except Exception as e:
            return t_send, 0, 0, False, f"err:{type(e).__name__}"
