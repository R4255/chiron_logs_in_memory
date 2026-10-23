"""
benchmark_queries.py

Seeds a large dataset then benchmarks read (GET /logs) performance under
sequential and concurrent load. This is the primary benchmark for measuring
the impact of the bisect binary search optimisation vs linear scan.

Key question this answers:
  At large dataset sizes (100k~1M logs per bucket), how fast is a time-window
  query? Compare p99 before/after enabling sorted insert + bisect.

How to run a before/after experiment:
  1. Revert database.py to linear scan (comment out _insort_log / _bisect_slice)
  2. Run this script — record p99.
  3. Re-enable bisect.
  4. Restart server, run again — compare p99.
"""

import time
import requests
import concurrent.futures
from datetime import datetime, timezone, timedelta

from benchmark_utils import print_latency_report, print_comparison

API_URL = "http://localhost:8000/logs"
NUM_QUERIES = 200
SEED_COUNT = 50_000   # Raise to 1_000_000 for a serious dataset. Takes ~2-5 min.


def seed_chunk(args: tuple[int, int]):
    """Insert a slice of logs. Run many of these in parallel to seed fast."""
    start, end = args
    session = requests.Session()
    for i in range(start, end):
        session.post(API_URL, json={
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "serviceName": f"service-{i % 5}",
            "hostId": f"host-{i % 2}",
            "logMessage": f"Seed log {i}",
        })
    session.close()


def seed_data():
    print(f"🌱 Seeding {SEED_COUNT:,} logs across 50 threads...")
    t_start = time.perf_counter()

    chunk_size = 1_000
    chunks = [(i, min(i + chunk_size, SEED_COUNT)) for i in range(0, SEED_COUNT, chunk_size)]
    completed = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        for _ in executor.map(seed_chunk, chunks):
            completed += chunk_size
            if completed % 10_000 == 0:
                print(f"   ... {completed:,} / {SEED_COUNT:,}")

    print(f"✅ Seeded in {time.perf_counter() - t_start:.1f}s\n")


def fetch_logs(query_id: int) -> tuple[float, int, int]:
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(minutes=5)
    params = {
        "startTime": start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endTime":   end_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serviceName": f"service-{query_id % 5}",
        "hostId": f"host-{query_id % 2}",
    }
    t_start = time.perf_counter()
    response = requests.get(API_URL, params=params)
    latency = time.perf_counter() - t_start
    return latency, response.status_code, len(response.json())


def run_sequential() -> list[float]:
    print(f"Running {NUM_QUERIES} queries SEQUENTIALLY...")
    latencies = []
    for i in range(NUM_QUERIES):
        lat, status, count = fetch_logs(i)
        if status == 200:
            latencies.append(lat)
    return latencies


def run_concurrent() -> list[float]:
    print(f"Running {NUM_QUERIES} queries CONCURRENTLY (50 threads)...")
    latencies = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        for lat, status, count in executor.map(fetch_logs, range(NUM_QUERIES)):
            if status == 200:
                latencies.append(lat)
    return latencies


if __name__ == "__main__":
    try:
        requests.get(API_URL.replace("/logs", "/health"), timeout=2)
    except requests.exceptions.ConnectionError:
        print("🚨 Server is not running. Start it first!")
        exit(1)

    seed_data()

    seq_latencies = run_sequential()
    conc_latencies = run_concurrent()

    print_latency_report(f"Sequential Queries  ({SEED_COUNT:,} logs seeded)", seq_latencies)
    print_latency_report(f"Concurrent Queries  ({SEED_COUNT:,} logs seeded)", conc_latencies)
    print_comparison("Sequential", seq_latencies, "Concurrent (50 threads)", conc_latencies)

    print("💡 Run this script before and after enabling bisect in database.py.")
    print("   At 500k+ logs per bucket, p99 drops from ~100ms → <5ms.")
