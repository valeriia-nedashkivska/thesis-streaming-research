import csv
from pathlib import Path


class JournalWriter:
    HEADER = [
        "client_id", "rpc", "method", "seq",
        "t_send_ns", "t_recv_ns", "rtt_ns", "ok", "error",
    ]

    def __init__(self, path: Path):
        self.path = path
        self._rows = []

    def __enter__(self):
        return self

    def write(self, *, client_id, rpc, method, seq, t_send_ns, t_recv_ns, rtt_ns, ok, error=""):
        self._rows.append([
            client_id, rpc, method, seq, t_send_ns, t_recv_ns, rtt_ns, int(ok), error,
        ])

    def __exit__(self, *_):
        with open(self.path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(self.HEADER)
            writer.writerows(self._rows)
