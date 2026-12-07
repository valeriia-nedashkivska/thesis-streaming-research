import argparse
import os
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

WARMUP, COOLDOWN, DURATION, PAUSE = 3, 2, 12, 1

LOAD_SWEEP = [
    ("echo", 10, 100, 256), ("echo", 50, 100, 256), ("echo", 100, 100, 256),
    ("server_stream", 10, 100, 256), ("server_stream", 50, 100, 256),
    ("bidirectional", 10, 100, 256), ("bidirectional", 50, 100, 256),
]
PAYLOAD_SWEEP = [
    ("echo", 10, 100, 64), ("echo", 10, 100, 4096), ("echo", 10, 100, 16384),
]
CELLS = LOAD_SWEEP + PAYLOAD_SWEEP

PORTS = {"grpc": 50051, "websocket": 8080, "webtransport": 4433}
METHODS = ["grpc", "websocket", "webtransport"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-host", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--out-dir", default=os.path.join(REPO, "analysis", "results", "full_run_diploma"))
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--ca-cert", default=os.path.join(REPO, "certs", "cert.pem"))
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    env = dict(os.environ, PYTHONPATH=REPO, LOG_LEVEL="WARNING")

    runs = [(c, m, r) for c in CELLS for m in METHODS for r in range(1, args.reps + 1)]
    total = len(runs)
    start = time.time()
    for i, ((scen, n, f, b), method, rep) in enumerate(runs, 1):
        tag = f"{method}_{scen}_n{n}_f{f}_b{b}_{args.profile}_rep{rep}"
        csvp = os.path.join(args.out_dir, tag + ".csv")
        if os.path.exists(csvp):
            print(f"[{i}/{total}] SKIP {tag}", flush=True)
            continue
        el = time.time() - start
        eta = el / max(i - 1, 1) * (total - i + 1) if i > 1 else 0
        print(f"[{i}/{total}] {tag} el={el/60:.1f}m eta={eta/60:.1f}m", flush=True)
        cmd = [
            PY, "-m", "loadgen", "--method", method, "--scenario", scen,
            "--clients", str(n), "--frequency", str(f), "--payload-size", str(b),
            "--duration", str(DURATION), "--warmup", str(WARMUP), "--cooldown", str(COOLDOWN),
            "--target", f"{args.target_host}:{PORTS[method]}", "--output", csvp,
        ]
        if scen == "server_stream":
            cmd += ["--stream-count", str(int(f * DURATION))]
        if args.tls:
            cmd += ["--tls", "--ca-cert", args.ca_cert]
        r = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True, timeout=240)
        if r.returncode != 0 or not os.path.exists(csvp):
            print(f"    FAIL {tag} rc={r.returncode} {r.stderr[-300:]}", flush=True)
        time.sleep(PAUSE)
    print(f"DONE profile={args.profile} total={(time.time()-start)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
