import asyncio
import time
import grpc
# import sys
# import os

# # sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.generated import benchmark_pb2, benchmark_pb2_grpc

async def test_echo(stub):
    print("\n--- Echo ---")
    msg = benchmark_pb2.BenchmarkMessage(
        seq=1, client_ts=time.time_ns(), payload=b"hello"
    )
    ack = await stub.Echo(msg)
    rtt_ms = (time.time_ns() - msg.client_ts) / 1e6
    print(f"  seq={ack.seq}, server_ts={ack.server_ts}, RTT={rtt_ms:.2f} ms")


async def test_server_stream(stub):
    print("\n--- ServerStream ---")
    req = benchmark_pb2.StreamRequest(count=5, frequency_hz=10, payload_size=128)
    count = 0
    async for ack in stub.ServerStream(req):
        count += 1
        print(f"  ack seq={ack.seq}, server_ts={ack.server_ts}")
    print(f"  received {count} messages")


async def test_bi_stream(stub):
    print("\n--- BiStream ---")

    async def gen():
        for i in range(5):
            yield benchmark_pb2.BenchmarkMessage(
                seq=i, client_ts=time.time_ns(), payload=b"x" * 64
            )
            await asyncio.sleep(0.05)

    count = 0
    async for ack in stub.BiStream(gen()):
        count += 1
        rtt_ms = (time.time_ns() - ack.client_ts) / 1e6
        print(f"  ack seq={ack.seq}, RTT={rtt_ms:.2f} ms")
    print(f"  received {count} messages")


async def main():
    async with grpc.aio.insecure_channel("localhost:50051") as channel:
        stub = benchmark_pb2_grpc.BenchmarkServiceStub(channel)
        await test_echo(stub)
        await test_server_stream(stub)
        await test_bi_stream(stub)


if __name__ == "__main__":
    asyncio.run(main())