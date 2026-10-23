"""
benchmark_concurrency.py

Measures raw ingestion throughput by firing POST /logs requests both
sequentially and concurrently, then reports full latency distributions.

Key question this answers:
  How much does the RWLock writer contention hurt throughput under
  concurrent ingestion? (p99 sequential vs p99 concurrent tells the story.)
"""

import time
import requests
import concurrent.futures
from datetime import datetime, timezone

from benchmark_utils import print_latency_report, print_comparison

API_URL = "http://localhost:8000/logs"
NUM_REQUESTS = 500  # Kept low so the benchmark completes in seconds.
                    # Raise to 50_000 for a serious stress test.


def generate_log(i: int) -> dict:
    return {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serviceName": f"service-{i % 5}",
        "hostId": f"host-{i % 2}",
        "logMessage": f"Benchmark log entry {i}",
    }


def send_request(log_data: dict) -> tuple[float, int]:
    start = time.perf_counter()
    response = requests.post(API_URL, json=log_data)
    return time.perf_counter() - start, response.status_code


def run_sequential() -> list[float]:
    print(f"Running {NUM_REQUESTS:,} requests SEQUENTIALLY...")
    latencies = []
    for i in range(NUM_REQUESTS):
        lat, status = send_request(generate_log(i))
        if status == 201:
            latencies.append(lat)
    return latencies


def run_concurrent() -> list[float]:
    print(f"Running {NUM_REQUESTS:,} requests CONCURRENTLY (50 threads)...")
    latencies = []
    logs = [generate_log(i) for i in range(NUM_REQUESTS)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        for lat, status in executor.map(send_request, logs):
            if status == 201:
                latencies.append(lat)
    return latencies


if __name__ == "__main__":
    try:
        requests.get(API_URL.replace("/logs", "/health"), timeout=2)
    except requests.exceptions.ConnectionError:
        print("🚨 Server is not running. Start it with:")
        print("   source log_venv/bin/activate")
        print("   uvicorn app.main:app --host 0.0.0.0 --port 8000")
        exit(1)

    seq_latencies = run_sequential()
    conc_latencies = run_concurrent()

    print_latency_report("Sequential Ingestion", seq_latencies)
    print_latency_report("Concurrent Ingestion (50 threads)", conc_latencies)

    # Side-by-side comparison — p99 gap reveals write lock contention cost
    print_comparison(
        "Sequential",   seq_latencies,
        "Concurrent",   conc_latencies,
    )
    print("💡 A high p99 gap between sequential and concurrent means writers")
    print("   are queuing behind each other. The RWLock is working as intended.")
