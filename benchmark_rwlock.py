"""
benchmark_rwlock.py

Tests the benefit of RWLock by flooding the server with concurrent heavy reads
(large time-window queries over a large dataset) and measuring read throughput.

Key question this answers:
  With RWLock, do concurrent reads actually run in parallel?
  A flat p50 across all 50 readers (≈ single-reader time) confirms they do.
  If p99 >> p50, some readers are being blocked — investigate lock contention.
"""

import time
import requests
import concurrent.futures
from datetime import datetime, timezone, timedelta

from benchmark_utils import print_latency_report

API_URL = "http://localhost:8000/logs"
SEED_COUNT = 5_000   # Reduced default; raise to 50_000 for a heavier test.


def seed_data():
    print(f"🌱 Seeding {SEED_COUNT:,} logs (all under service-1 / host-1)...")
    session = requests.Session()
    for i in range(SEED_COUNT):
        session.post(API_URL, json={
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "serviceName": "service-1",
            "hostId": "host-1",
            "logMessage": f"Seed log {i}",
        })
    session.close()
    print("✅ Seeding complete.\n")


def heavy_read(_: int) -> float:
    """
    Query a large time window that forces the server to scan a big slice.
    Returns the wall-clock latency of the request.
    """
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(minutes=60)
    params = {
        "startTime": start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endTime":   end_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serviceName": "service-1",
    }
    t_start = time.perf_counter()
    requests.get(API_URL, params=params)
    return time.perf_counter() - t_start


if __name__ == "__main__":
    try:
        requests.get(API_URL.replace("/logs", "/health"), timeout=2)
    except Exception:
        print("🚨 Please start the FastAPI server first!")
        exit(1)

    seed_data()

    print("Launching 50 concurrent heavy readers...")
    latencies = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        for lat in executor.map(heavy_read, range(50)):
            latencies.append(lat)

    print_latency_report("Concurrent Heavy Reads (50 readers, RWLock)", latencies)
    print("💡 If p50 ≈ single-reader time, reads are truly concurrent (RWLock working).")
    print("   If p50 >> single-reader time, readers are serialising (lock regression).")
