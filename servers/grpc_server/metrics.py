from prometheus_client import Counter, Histogram, Gauge

MSG_COUNTER = Counter(
    "benchmark_messages_total",
    "Total messages processed by the server",
    ["method", "rpc"],
)

PAYLOAD_BYTES = Counter(
    "benchmark_payload_bytes_total",
    "Total payload bytes processed (без службових заголовків)",
    ["method", "rpc"],
)

PROCESSING_TIME = Histogram(
    "benchmark_server_processing_seconds",
    "Час обробки одного повідомлення на сервері",
    ["method", "rpc"],
    buckets=(0.0001, 0.0005, 0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0),
)

ACTIVE_STREAMS = Counter(
    "benchmark_active_streams_total",
    "Кількість стримінгових сесій (для відстеження open/close балансу)",
    ["method", "rpc", "event"],  # event = "opened" | "closed"
)

CPU_PERCENT = Gauge(
    "benchmark_process_cpu_percent",
    "Process CPU percent (cgroup-aware)",
    ["method"],
)
MEMORY_BYTES = Gauge(
    "benchmark_process_memory_bytes",
    "Process RSS memory",
    ["method"],
)
THREADS = Gauge(
    "benchmark_process_threads",
    "Process thread count",
    ["method"],
)