import bisect
import time
import aiorwlock
from typing import List, Optional
from datetime import datetime
from collections import defaultdict, deque
from .models import LogEntry

# How many latency samples to keep in a rolling window per operation type.
# Older samples are automatically evicted (deque maxlen). This bounds memory usage.
_LATENCY_WINDOW = 10_000


def _percentile(sorted_data: list, p: float) -> float:
    """Return the p-th percentile (0-100) from a pre-sorted list, in milliseconds."""
    if not sorted_data:
        return 0.0
    idx = min(int(p / 100 * len(sorted_data)), len(sorted_data) - 1)
    return round(sorted_data[idx] * 1000, 3)  # convert seconds -> ms


class LatencyTracker:
    """
    Tracks operation latencies in a bounded rolling window and computes
    percentile statistics on demand.

    Why deque(maxlen=N)?  It is O(1) append AND automatically drops the oldest
    entry when full — no manual trimming needed and memory stays bounded.
    """

    def __init__(self, window: int = _LATENCY_WINDOW):
        self._samples: deque[float] = deque(maxlen=window)
        self._total_count: int = 0  # counts ALL ops, not just the last N

    def record(self, elapsed_seconds: float) -> None:
        self._samples.append(elapsed_seconds)
        self._total_count += 1

    def stats(self) -> dict:
        """Return a snapshot of key percentiles from the current window."""
        sorted_samples = sorted(self._samples)
        return {
            "count_total": self._total_count,
            "count_window": len(sorted_samples),
            "p50_ms": _percentile(sorted_samples, 50),
            "p75_ms": _percentile(sorted_samples, 75),
            "p95_ms": _percentile(sorted_samples, 95),
            "p99_ms": _percentile(sorted_samples, 99),
            "p999_ms": _percentile(sorted_samples, 99.9),
            "max_ms": round(max(sorted_samples) * 1000, 3) if sorted_samples else 0.0,
        }


def _insort_log(bucket: list, log: LogEntry) -> None:
    """
    Insert `log` into `bucket` maintaining ascending timestamp order.

    Uses bisect.insort with a key= function (available since Python 3.10).
    This lets every bucket stay sorted for free — no explicit sort() call needed.

    Complexity:
      - bisect_right to find insert position: O(log N)  ← fast
      - list.insert() to shift elements right:  O(N)    ← the unavoidable cost

    Trade-off: inserts are O(N) instead of O(1) (plain append).
    This is acceptable because in a log system, reads outnumber writes
    by orders of magnitude (often 100:1 or more). We pay a small cost
    on the write path to make every subsequent read dramatically faster.

    If write throughput becomes the bottleneck, the upgrade path is:
      sortedcontainers.SortedList — O(log N) insert AND O(log N) lookup.

      Reason is this --> bisect uses binary search which is O(log N)
      We need to move the elements to the right to insert into right position
      Which is order (N) time complexity op.
    """
    bisect.insort(bucket, log, key=lambda l: l.timestamp)


def _bisect_slice(bucket: list, t1: datetime, t2: datetime) -> list:
    """
    Return the sublist of logs whose timestamp falls in [t1, t2] using
    binary search — O(log K + result_size) instead of O(K) linear scan.

    This only works correctly because _insort_log keeps buckets sorted.
    If a bucket were unsorted, bisect would return garbage silently.

    bisect_left  → first index where timestamp >= t1
    bisect_right → first index where timestamp >  t2
    bucket[lo:hi] slices exactly the matching window — zero wasted comparisons.
    """
    lo = bisect.bisect_left(bucket, t1, key=lambda l: l.timestamp)
    hi = bisect.bisect_right(bucket, t2, key=lambda l: l.timestamp)
    return bucket[lo:hi]


class InMemoryLogDB:
    def __init__(self):
        # We index logs by specific combinations for O(1) bucket lookup,
        # then use binary search for O(log K + result) time filtering.
        # Each bucket is kept in ascending timestamp order by _insort_log().
        self._by_service: defaultdict[str, list] = defaultdict(list)
        self._by_host: defaultdict[str, list] = defaultdict(list)
        self._by_service_host: defaultdict[tuple, list] = defaultdict(list)

        # Use an RWLock to allow multiple concurrent readers but exclusive writers.
        self._lock = aiorwlock.RWLock()

        # Separate latency trackers for writes and reads so we can report them
        # independently at the /metrics endpoint.
        self._write_tracker = LatencyTracker()
        self._read_tracker = LatencyTracker()

    async def add_log(self, log: LogEntry) -> None:
        """
        Ingest one log entry.

        The writer lock guarantees exclusive access — no concurrent reads or writes
        can happen while we are inserting into the indexes.

        Each bucket is kept sorted via _insort_log() so that binary search
        works correctly on every subsequent read.

        Latency is measured from *before* lock acquisition so we capture real
        write cost including any time spent waiting for the lock.
        """
        t_start = time.perf_counter()

        async with self._lock.writer:
            # Insert into each index in sorted timestamp order.
            # O(log N) find + O(N) shift per bucket — 3 buckets total.
            _insort_log(self._by_service[log.serviceName], log)
            _insort_log(self._by_host[log.hostId], log)
            _insort_log(self._by_service_host[(log.serviceName, log.hostId)], log)

        self._write_tracker.record(time.perf_counter() - t_start)
        
    async def get_logs(
        self,
        t1: datetime,
        t2: datetime,
        service_name: Optional[str] = None,
        host_id: Optional[str] = None,
    ) -> List[LogEntry]:
        """
        Query logs within [t1, t2] filtered by optional service_name and/or host_id.

        Step 1 — O(1) dict lookup: pick the most selective index bucket.
        Step 2 — O(log K + result): binary search within that bucket.

        Because buckets are kept sorted by timestamp (guaranteed by add_log),
        bisect_left/right can skip directly to the time window with no wasted
        comparisons — unlike the previous O(K) linear scan.

        The reader lock allows unlimited concurrent readers.
        It only blocks if a writer currently holds the writer lock.
        Latency is measured from before lock acquisition so wait time is included.
        """
        t_start = time.perf_counter()

        async with self._lock.reader:
            # Pick the most restrictive index bucket first (O(1) dict lookup).
            if service_name and host_id:
                target_bucket = self._by_service_host.get((service_name, host_id), [])
            elif service_name:
                target_bucket = self._by_service.get(service_name, [])
            elif host_id:
                target_bucket = self._by_host.get(host_id, [])
            else:
                target_bucket = []

            # Binary search: O(log K + result_size) — no wasted comparisons.
            filtered = _bisect_slice(target_bucket, t1, t2)

        self._read_tracker.record(time.perf_counter() - t_start)
        return filtered

    def get_metrics(self) -> dict:
        """
        Return a snapshot of operational metrics suitable for the /metrics endpoint.
        Accessing _tracker.stats() is intentionally outside any lock because:
          - these are plain Python int/float fields (reads are atomic at the CPython level)
          - this is a best-effort metrics endpoint, not a transactional query
        """
        return {
            "storage": {
                "total_logs": self._write_tracker._total_count,
                "service_buckets": len(self._by_service),
                "host_buckets": len(self._by_host),
            },
            "write_latency": self._write_tracker.stats(),
            "read_latency": self._read_tracker.stats(),
        }


# Singleton instance — one DB per process lifetime.
db = InMemoryLogDB()
