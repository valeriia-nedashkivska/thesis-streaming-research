import argparse
import asyncio
import logging
import sys
from pathlib import Path

from loadgen.runner import run_scenario


def parse_args():
    p = argparse.ArgumentParser(prog="loadgen", description="Streaming benchmark load generator")
    p.add_argument("--method", choices=["grpc", "websocket", "webtransport"], required=True)
    p.add_argument("--scenario", choices=["echo", "server_stream", "bidirectional"], required=True)
    p.add_argument("--clients", type=int, required=True)
    p.add_argument("--frequency", type=float, default=10.0,
                   help="messages per second per client (для server_stream — Гц генерації сервером)")
    p.add_argument("--payload-size", type=int, default=256)
    p.add_argument("--duration", type=float, default=60.0)
    p.add_argument("--warmup", type=float, default=5.0)
    p.add_argument("--cooldown", type=float, default=3.0)
    p.add_argument("--target", required=True, help="host:port (gRPC) or host:port (WS)")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--timeout", type=float, default=5.0)
    p.add_argument("--stream-count", type=int, default=600,
                   help="server_stream: скільки повідомлень повертає сервер")
    p.add_argument("--tls", action="store_true",
                   help="увімкнути TLS для gRPC (secure) і WebSocket (wss); WebTransport завжди над TLS")
    p.add_argument("--ca-cert", default=None,
                   help="кореневий сертифікат для gRPC TLS (self-signed cert.pem)")
    p.add_argument("--log-level", default="INFO")
    return p.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(
        level=args.log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32" and args.method == "webtransport":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_scenario(args))


if __name__ == "__main__":
    main()