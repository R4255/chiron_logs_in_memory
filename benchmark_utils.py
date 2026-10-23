"""
benchmark_utils.py — Shared latency reporting utilities for all benchmark scripts.

Why percentiles over averages?
  An average hides tail latency. If 99 requests take 5ms and 1 takes 5000ms,
  your average is ~55ms — which sounds alarming but hides the real story:
  99% of users had a great experience. Likewise, an average can look fine
  while a small but real fraction of users suffer.

  Percentiles tell the truth:
    p50  → what the typical user sees        (optimize UX here)
    p95  → what almost everyone sees         (good SLA target)
    p99  → the worst 1% of requests          (FAANG teams care a lot here)
    p999 → the extreme tail                  (critical in high-fan-out systems)
"""


def percentile(sorted_ms: list[float], p: float) -> float:
    """Return the p-th percentile (0-100) from a pre-sorted list of millisecond values."""
    if not sorted_ms:
        return 0.0
    idx = min(int(p / 100 * len(sorted_ms)), len(sorted_ms) - 1)
    return sorted_ms[idx]


def print_latency_report(title: str, latencies_seconds: list[float]) -> None:
    """
    Print a full latency distribution report from a list of raw latency measurements.

    Args:
        title: Human-readable label for this benchmark run.
        latencies_seconds: Raw latencies in seconds (as returned by time.time() diffs).
    """
    if not latencies_seconds:
        print(f"\n[{title}] — No data recorded.\n")
        return

    n = len(latencies_seconds)
    total_s = sum(latencies_seconds)
    ms = sorted(l * 1000 for l in latencies_seconds)

    # Throughput: requests / total elapsed wall time is only meaningful for
    # sequential runs. For concurrent runs, it reflects parallel throughput.
    throughput = n / total_s if total_s > 0 else 0

    bar_chars = "━" * 50
    print(f"\n┌{bar_chars}┐")
    print(f"│  {title:<48}│")
    print(f"├{bar_chars}┤")
    print(f"│  {'Requests:':<20} {n:>10,}{'':>18}│")
    print(f"│  {'Throughput:':<20} {throughput:>10.1f} req/sec{' ':>10}│")
    print(f"├{bar_chars}┤")
    print(f"│  {'Percentile':<20} {'Latency (ms)':>12}{'':>18}│")
    print(f"│  {'──────────':<20} {'────────────':>12}{'':>18}│")
    print(f"│  {'p50  (median):':<20} {percentile(ms, 50):>12.3f}{'':>18}│")
    print(f"│  {'p75:':<20} {percentile(ms, 75):>12.3f}{'':>18}│")
    print(f"│  {'p95:':<20} {percentile(ms, 95):>12.3f}{'':>18}│")
    print(f"│  {'p99:':<20} {percentile(ms, 99):>12.3f}{'':>18}│")
    print(f"│  {'p99.9:':<20} {percentile(ms, 99.9):>12.3f}{'':>18}│")
    print(f"│  {'max:':<20} {max(ms):>12.3f}{'':>18}│")
    print(f"└{bar_chars}┘\n")


def print_comparison(
    baseline_title: str,
    baseline_latencies: list[float],
    comparison_title: str,
    comparison_latencies: list[float],
) -> None:
    """
    Print a side-by-side comparison of two benchmark runs at the percentile level.
    Useful for before/after experiments (e.g. linear scan vs bisect).
    """
    if not baseline_latencies or not comparison_latencies:
        print("[comparison] One or both datasets are empty.")
        return

    a_ms = sorted(l * 1000 for l in baseline_latencies)
    b_ms = sorted(l * 1000 for l in comparison_latencies)

    pcts = [50, 75, 95, 99, 99.9]

    bar_chars = "━" * 62
    print(f"\n┌{bar_chars}┐")
    print(f"│  {'Comparison Report':<60}│")
    print(f"├{bar_chars}┤")
    print(f"│  {'Percentile':<10} {baseline_title:>20} {comparison_title:>20} {'Δ':>8}│")
    print(f"│  {'──────────':<10} {'────────────────────':>20} {'────────────────────':>20} {'────────':>8}│")

    for p in pcts:
        a_val = percentile(a_ms, p)
        b_val = percentile(b_ms, p)
        delta = b_val - a_val
        sign = "+" if delta >= 0 else ""
        label = f"p{p}:"
        print(f"│  {label:<10} {a_val:>19.3f}ms {b_val:>19.3f}ms {sign}{delta:>6.3f}ms│")

    print(f"└{bar_chars}┘\n")
