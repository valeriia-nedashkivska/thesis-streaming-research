import asyncio
import sys
import time
# from pathlib import Path

# гарантуємо, що корінь проєкту у sys.path,
# незалежно від того, як саме запустили скрипт
# sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import websockets
from shared.generated import benchmark_pb2


async def test_echo(uri: str) -> None:
    print("\n--- Echo ---")
    async with websockets.connect(uri + "/echo") as ws:
        for i in range(3):
            msg = benchmark_pb2.BenchmarkMessage(
                seq=i, client_ts=time.time_ns(), payload=b"hello"
            )
            await ws.send(msg.SerializeToString())
            raw = await ws.recv()
            ack = benchmark_pb2.BenchmarkAck()
            ack.ParseFromString(raw)
            rtt_ms = (time.time_ns() - msg.client_ts) / 1e6
            print(f"  seq={ack.seq}, server_ts={ack.server_ts}, RTT={rtt_ms:.2f} ms")


async def test_server_stream(uri: str) -> None:
    print("\n--- ServerStream ---")
    async with websockets.connect(uri + "/server-stream") as ws:
        req = benchmark_pb2.StreamRequest(count=5, frequency_hz=10, payload_size=128)
        await ws.send(req.SerializeToString())
        count = 0
        async for raw in ws:
            ack = benchmark_pb2.BenchmarkAck()
            ack.ParseFromString(raw)
            count += 1
            print(f"  ack seq={ack.seq}, server_ts={ack.server_ts}")
            if count >= req.count:
                break
        print(f"  received {count} messages")


async def test_bi_stream(uri: str) -> None:
    print("\n--- BiStream ---")
    async with websockets.connect(uri + "/bi-stream") as ws:

        async def sender():
            for i in range(5):
                msg = benchmark_pb2.BenchmarkMessage(
                    seq=i, client_ts=time.time_ns(), payload=b"x" * 64
                )
                await ws.send(msg.SerializeToString())
                await asyncio.sleep(0.05)

        async def receiver():
            count = 0
            async for raw in ws:
                ack = benchmark_pb2.BenchmarkAck()
                ack.ParseFromString(raw)
                count += 1
                rtt_ms = (time.time_ns() - ack.client_ts) / 1e6
                print(f"  ack seq={ack.seq}, RTT={rtt_ms:.2f} ms")
                if count >= 5:
                    break

        await asyncio.gather(sender(), receiver())


async def main():
    uri = "ws://localhost:8080"
    await test_echo(uri)
    await test_server_stream(uri)
    await test_bi_stream(uri)


if __name__ == "__main__":
    asyncio.run(main())