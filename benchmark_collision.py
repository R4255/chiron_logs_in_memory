"""
benchmark_collision.py

The most interesting benchmark: fires heavy readers and fast writers at the
same time. Measures write latency *while* readers hold the read lock.

Key question this answers:
  How much do long-running reads delay incoming writes?
  Baseline (writers alone) vs collision (writers blocked by readers) shows the
  real cost of the read-write lock asymmetry. This is "write starvation" in
  action — a core systems design tradeoff.

What to look for:
  - AVG write latency collision >> baseline → writers queuing behind readers
  - p99 collision >> p50 collision         → some writers wait much longer
  - If aiorwlock has writer preference, the gap should be bounded
"""

import time
import requests
import concurrent.futures
from datetime import datetime, timezone, timedelta

from benchmark_utils import print_latency_report, print_comparison

API_URL = "http://localhost:8000/logs"
SEED_COUNT = 5_000  # Enough to make reads non-trivial; raise for heavier pressure.


def seed_data():
    print(f"🌱 Seeding {SEED_COUNT:,} logs to create read pressure...")
    session = requests.Session()
    for i in range(SEED_COUNT):
        session.post(API_URL, json={
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "serviceName": f"service-{i % 2}",
            "hostId": "host-1",
            "logMessage": f"Seed log {i}",
        })
    session.close()
    print("✅ Seeding complete.\n")


def slow_reader(query_id: int) -> float:
    """Simulate a user requesting a massive date range — forces a big scan."""
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(minutes=60)
    params = {
        "startTime": start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endTime":   end_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serviceName": "service-1",
    }
    t_start = time.perf_counter()
    response = requests.get(API_URL, params=params)
    latency = time.perf_counter() - t_start
    print(f"   📖 [Reader {query_id:>2}] {latency*1000:.1f} ms  ({len(response.json())} logs)")
    return latency


def fast_writer(write_id: int) -> float:
    """Simulate a live telemetry log trying to insert — should be instant."""
    log_data = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serviceName": "service-telemetry",
        "hostId": "host-writer",
        "logMessage": f"Live telemetry {write_id}",
    }
    t_start = time.perf_counter()
    requests.post(API_URL, json=log_data)
    latency = time.perf_counter() - t_start
    if write_id % 25 == 0:
        print(f"   ✍️  [Writer {write_id:>3}] {latency*1000:.1f} ms")
    return latency


def test_isolated_writers() -> list[float]:
    """Baseline: writers when no one is reading."""
    print("─" * 55)
    print("🟢  BASELINE — 100 Writers, Zero Readers")
    print("─" * 55)
    latencies = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        for lat in executor.map(fast_writer, range(100)):
            latencies.append(lat)
    time.sleep(0.5)  # Let the server settle
    return latencies


def test_collision() -> list[float]:
    """Hot path: blast heavy reads, fire writes at the same time."""
    print("─" * 55)
    print("🔴  COLLISION — 10 Heavy Readers + 100 Writers simultaneously")
    print("─" * 55)
    write_latencies = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=30) as executor:
        print("🚀 Launching heavy readers...")
        for i in range(10):
            executor.submit(slow_reader, i)

        # Give readers ~100ms to acquire the read lock before writers arrive
        time.sleep(0.1)

        print("🚀 Firing writers into the blocked server...")
        futures = [executor.submit(fast_writer, i) for i in range(100)]
        for f in concurrent.futures.as_completed(futures):
            write_latencies.append(f.result())

    return write_latencies


if __name__ == "__main__":
    try:
        requests.get(API_URL.replace("/logs", "/health"), timeout=2)
    except Exception:
        print("🚨 Please start the FastAPI server first!")
        exit(1)

    seed_data()
    baseline = test_isolated_writers()
    collision = test_collision()

    print_latency_report("Baseline Write Latency (no readers)", baseline)
    print_latency_report("Collision Write Latency (blocked by readers)", collision)
    print_comparison("Baseline (no readers)", baseline, "Collision (readers active)", collision)

    print("💡 The Δ at p99 is the 'write starvation cost' — the price writers pay")
    print("   while readers hold the RWLock. A well-implemented RWLock bounds this.")
