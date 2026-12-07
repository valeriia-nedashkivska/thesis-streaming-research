import asyncio
import logging
import random
import time

from loadgen.clients import GrpcClient, WsClient, WebTransportClient, now_ns
from loadgen.journal import JournalWriter
from shared.generated import benchmark_pb2

logger = logging.getLogger(__name__)

PATH_MAP = {
    "echo": "/echo",
    "server_stream": "/server-stream",
    "bidirectional": "/bi-stream",
}


def make_client(args, shared_stub=None):
    if args.method == "grpc":
        return GrpcClient(args.target, tls=args.tls, ca_cert=args.ca_cert, stub=shared_stub)
    if args.method == "webtransport":
        return WebTransportClient(args.target, PATH_MAP[args.scenario])
    return WsClient(args.target, PATH_MAP[args.scenario], tls=args.tls)


async def echo_client(args, client_id, journal, payload, t_warmup_end, t_measure_end,
                      shared_stub=None):
    await asyncio.sleep(random.uniform(0, max(args.warmup, 0)))
    period = 1.0 / max(args.frequency, 1e-6)

    async with make_client(args, shared_stub) as client:
        seq = 0
        while time.time() < t_warmup_end:
            await client.echo(seq, payload, args.timeout)
            seq += 1

        next_t = time.time()
        while time.time() < t_measure_end:
            t_send, t_recv, rtt, ok, err = await client.echo(seq, payload, args.timeout)
            journal.write(
                client_id=client_id, rpc="echo", method=args.method, seq=seq,
                t_send_ns=t_send, t_recv_ns=t_recv, rtt_ns=rtt, ok=ok, error=err,
            )
            seq += 1
            next_t += period
            delay = next_t - time.time()
            if delay > 0:
                await asyncio.sleep(delay)

        await asyncio.sleep(args.cooldown)


async def server_stream_client(args, client_id, journal, t_warmup_end, t_measure_end,
                               shared_stub=None):
    await asyncio.sleep(random.uniform(0, max(args.warmup, 0)))
    received = set()

    async with make_client(args, shared_stub) as client:
        if args.method == "grpc":
            stream = client.stub.ServerStream(benchmark_pb2.StreamRequest(
                count=args.stream_count,
                frequency_hz=int(args.frequency),
                payload_size=args.payload_size,
            ))
            async for ack in stream:
                t_recv = now_ns()
                if t_warmup_end <= time.time() <= t_measure_end:
                    received.add(ack.seq)
                    journal.write(
                        client_id=client_id, rpc="server_stream", method="grpc", seq=ack.seq,
                        t_send_ns=ack.server_ts, t_recv_ns=t_recv, rtt_ns=t_recv - ack.server_ts,
                        ok=True, error="",
                    )
        elif args.method == "webtransport":
            req = benchmark_pb2.StreamRequest(
                count=args.stream_count,
                frequency_hz=int(args.frequency),
                payload_size=args.payload_size,
            )
            await client.send(req.SerializeToString())
            seen = 0
            while seen < args.stream_count:
                try:
                    raw = await client.recv(args.timeout)
                except asyncio.TimeoutError:
                    break
                except Exception:
                    break
                t_recv = now_ns()
                ack = benchmark_pb2.BenchmarkAck()
                ack.ParseFromString(raw)
                seen += 1
                if t_warmup_end <= time.time() <= t_measure_end:
                    received.add(ack.seq)
                    journal.write(
                        client_id=client_id, rpc="server_stream", method="webtransport", seq=ack.seq,
                        t_send_ns=ack.server_ts, t_recv_ns=t_recv, rtt_ns=t_recv - ack.server_ts,
                        ok=True, error="",
                    )
        else:
            req = benchmark_pb2.StreamRequest(
                count=args.stream_count,
                frequency_hz=int(args.frequency),
                payload_size=args.payload_size,
            )
            await client.ws.send(req.SerializeToString())
            seen = 0
            while seen < args.stream_count:
                try:
                    raw = await asyncio.wait_for(client.ws.recv(), timeout=args.timeout)
                except asyncio.TimeoutError:
                    break
                except Exception:
                    break
                t_recv = now_ns()
                ack = benchmark_pb2.BenchmarkAck()
                ack.ParseFromString(raw)
                seen += 1
                if t_warmup_end <= time.time() <= t_measure_end:
                    received.add(ack.seq)
                    journal.write(
                        client_id=client_id, rpc="server_stream", method="websocket", seq=ack.seq,
                        t_send_ns=ack.server_ts, t_recv_ns=t_recv, rtt_ns=t_recv - ack.server_ts,
                        ok=True, error="",
                    )

    if received:
        lo, hi = min(received), max(received)
        for s in range(lo, hi + 1):
            if s not in received:
                journal.write(
                    client_id=client_id, rpc="server_stream", method=args.method, seq=s,
                    t_send_ns=0, t_recv_ns=0, rtt_ns=0, ok=False, error="gap",
                )


async def bidirectional_client(args, client_id, journal, payload, t_warmup_end, t_measure_end,
                               shared_stub=None):
    await asyncio.sleep(random.uniform(0, max(args.warmup, 0)))
    period = 1.0 / max(args.frequency, 1e-6)
    pending: dict[int, tuple[int, bool]] = {}

    async with make_client(args, shared_stub) as client:
        if args.method == "grpc":
            async def send_iter():
                seq = 0
                next_t = time.time()
                while time.time() < t_measure_end:
                    t_send = now_ns()
                    in_win = t_warmup_end <= time.time() <= t_measure_end
                    pending[seq] = (t_send, in_win)
                    yield benchmark_pb2.BenchmarkMessage(
                        seq=seq, client_ts=t_send, payload=payload
                    )
                    seq += 1
                    next_t += period
                    delay = next_t - time.time()
                    if delay > 0:
                        await asyncio.sleep(delay)

            ack_stream = client.stub.BiStream(send_iter())
            async for ack in ack_stream:
                t_recv = now_ns()
                rec = pending.pop(ack.seq, None)
                if rec is None:
                    continue
                t_send, in_win = rec
                if in_win:
                    journal.write(
                        client_id=client_id, rpc="bidirectional", method="grpc", seq=ack.seq,
                        t_send_ns=t_send, t_recv_ns=t_recv, rtt_ns=t_recv - t_send,
                        ok=True, error="",
                    )
        else:
            is_wt = args.method == "webtransport"
            stop = asyncio.Event()

            async def sender():
                seq = 0
                next_t = time.time()
                while not stop.is_set() and time.time() < t_measure_end:
                    t_send = now_ns()
                    in_win = t_warmup_end <= time.time() <= t_measure_end
                    pending[seq] = (t_send, in_win)
                    msg = benchmark_pb2.BenchmarkMessage(seq=seq, client_ts=t_send, payload=payload)
                    try:
                        if is_wt:
                            await client.send(msg.SerializeToString())
                        else:
                            await client.ws.send(msg.SerializeToString())
                    except Exception:
                        stop.set()
                        return
                    seq += 1
                    next_t += period
                    delay = next_t - time.time()
                    if delay > 0:
                        await asyncio.sleep(delay)

            async def receiver():
                while not stop.is_set():
                    try:
                        if is_wt:
                            raw = await client.recv(1.0)
                        else:
                            raw = await asyncio.wait_for(client.ws.recv(), timeout=1.0)
                    except asyncio.TimeoutError:
                        continue
                    except Exception:
                        return
                    t_recv = now_ns()
                    ack = benchmark_pb2.BenchmarkAck()
                    ack.ParseFromString(raw)
                    rec = pending.pop(ack.seq, None)
                    if rec is None:
                        continue
                    t_send, in_win = rec
                    if in_win:
                        journal.write(
                            client_id=client_id, rpc="bidirectional", method=args.method, seq=ack.seq,
                            t_send_ns=t_send, t_recv_ns=t_recv, rtt_ns=t_recv - t_send,
                            ok=True, error="",
                        )

            send_task = asyncio.create_task(sender())
            recv_task = asyncio.create_task(receiver())
            await send_task
            await asyncio.sleep(min(args.cooldown, 5.0))
            stop.set()
            recv_task.cancel()

    for seq, (t_send, in_win) in pending.items():
        if in_win:
            journal.write(
                client_id=client_id, rpc="bidirectional", method=args.method, seq=seq,
                t_send_ns=t_send, t_recv_ns=0, rtt_ns=0, ok=False, error="noack",
            )


async def run_scenario(args):
    payload = b"x" * max(args.payload_size, 0)
    t_start = time.time()
    t_warmup_end = t_start + args.warmup
    t_measure_end = t_warmup_end + args.duration

    logger.info(
        "scenario=%s method=%s n=%d f=%.1f b=%d tau=%.1f tls=%s",
        args.scenario, args.method, args.clients, args.frequency,
        args.payload_size, args.duration, args.tls,
    )

    with JournalWriter(args.output) as journal:
        tasks = []
        for cid in range(args.clients):
            if args.scenario == "echo":
                t = echo_client(args, cid, journal, payload, t_warmup_end, t_measure_end)
            elif args.scenario == "server_stream":
                t = server_stream_client(args, cid, journal, t_warmup_end, t_measure_end)
            else:
                t = bidirectional_client(args, cid, journal, payload, t_warmup_end, t_measure_end)
            tasks.append(t)
        await asyncio.gather(*tasks, return_exceptions=False)

    logger.info("done -> %s", args.output)
