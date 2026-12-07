import os
import socket
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
CERT = os.path.join(REPO, "certs", "cert.pem")
ENV = dict(
    os.environ,
    PYTHONPATH=REPO,
    LOG_LEVEL="WARNING",
    TLS="1",
)
OUT = os.path.join(REPO, "analysis", "results", "_smoke")
os.makedirs(OUT, exist_ok=True)

TARGETS = {"grpc": "127.0.0.1:50051", "websocket": "127.0.0.1:8080", "webtransport": "127.0.0.1:4433"}


def wait_tcp(port, t=25):
    end = time.time() + t
    while time.time() < end:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.3)
    return False


def rows_ok(path):
    if not os.path.exists(path):
        return (0, 0)
    ok = total = 0
    with open(path, encoding="utf-8") as f:
        next(f, None)
        for line in f:
            parts = line.strip().split(",")
            if len(parts) < 8:
                continue
            total += 1
            if parts[7] == "1":
                ok += 1
    return (ok, total)


def main():
    servers = [
        subprocess.Popen([PY, "-m", "servers.grpc_server.main"], cwd=REPO, env=ENV),
        subprocess.Popen([PY, "-m", "servers.ws_server.main"], cwd=REPO, env=ENV),
        subprocess.Popen([PY, "-m", "servers.wt_server.main"], cwd=REPO, env=ENV),
    ]
    results = {}
    try:
        if not (wait_tcp(50051) and wait_tcp(8080)):
            print("TCP servers did not start")
            return
        time.sleep(2.0)  # QUIC/UDP server warmup
        for method in ("grpc", "websocket", "webtransport"):
            for scenario in ("echo", "server_stream", "bidirectional"):
                tag = f"{method}_{scenario}"
                csvp = os.path.join(OUT, tag + ".csv")
                if os.path.exists(csvp):
                    os.remove(csvp)
                args = [
                    PY, "-m", "loadgen", "--method", method, "--scenario", scenario,
                    "--clients", "2", "--frequency", "50", "--payload-size", "256",
                    "--duration", "2", "--warmup", "1", "--cooldown", "1",
                    "--target", TARGETS[method], "--output", csvp, "--tls", "--ca-cert", CERT,
                ]
                if scenario == "server_stream":
                    args += ["--stream-count", "100"]
                r = subprocess.run(args, cwd=REPO, env=ENV, capture_output=True, text=True, timeout=60)
                ok, total = rows_ok(csvp)
                status = "OK" if ok > 0 else "FAIL"
                results[tag] = (ok, total, status)
                extra = "" if r.returncode == 0 else f" rc={r.returncode} {r.stderr[-300:]}"
                print(f"[{status}] {tag}: ok={ok} total={total}{extra}", flush=True)
    finally:
        for s in servers:
            s.terminate()
        time.sleep(1)
    bad = [t for t, (ok, _, _) in results.items() if ok == 0]
    print("\nSMOKE SUMMARY:", "ALL PASS" if not bad else f"FAILED: {bad}")


if __name__ == "__main__":
    main()
