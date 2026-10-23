import time
from fastapi import FastAPI, Query, HTTPException, Request, status
from typing import List, Optional
from datetime import datetime

from .models import LogEntry
from . import database

app = FastAPI(
    title="In-Memory Log Ingestion System",
    description="A concurrent and efficient FastAPI layer to store and query logs in-memory.",
)


@app.middleware("http")
async def add_response_time_header(request: Request, call_next):
    """
    Request timing middleware — runs around every HTTP request.

    Records total end-to-end latency (request parsing + handler + serialization)
    and stamps it onto the response as X-Response-Time-Ms.

    This is broader than the DB-internal latency tracked by LatencyTracker:
      DB tracker   → time inside add_log / get_logs (lock wait + compute)
      This header  → everything the client actually waits for

    The difference (header − DB time) reveals serialization + FastAPI overhead.
    You can observe this with: curl -v http://localhost:8000/logs?...
    """
    t_start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - t_start) * 1000
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.3f}"
    return response


@app.post("/logs", status_code=status.HTTP_201_CREATED, response_model=LogEntry)
async def ingest_log(log: LogEntry):
    """
    Ingest a new log entry into the system.
    Supports continuous concurrent ingestion via an async RWLock writer.
    """
    await database.db.add_log(log)
    return log


@app.get("/logs", response_model=List[LogEntry])
async def query_logs(
    startTime: datetime = Query(..., description="Start of the time interval (ISO 8601 format)"),
    endTime: datetime = Query(..., description="End of the time interval (ISO 8601 format)"),
    serviceName: Optional[str] = Query(None, description="Name of the microservice"),
    hostId: Optional[str] = Query(None, description="Identifier of the host"),
    limit: int = Query(1000, ge=1, le=10_000, description="Max number of results to return"),
):
    """
    Query indexed logs within a time range.

    Supported filter combinations:
    - serviceName only
    - hostId only
    - serviceName + hostId (most selective — hits the smallest index bucket)

    Results are capped at `limit` (default 1,000, max 10,000) to protect against
    unbounded response sizes that would OOM the server.
    """
    if startTime > endTime:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="startTime must be before or equal to endTime",
        )

    if not serviceName and not hostId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one of 'serviceName' or 'hostId' must be provided.",
        )

    logs = await database.db.get_logs(
        t1=startTime,
        t2=endTime,
        service_name=serviceName,
        host_id=hostId,
    )
    return logs[:limit]


@app.get("/health")
async def health_check():
    """
    Liveness probe. Returns immediately without acquiring any locks.
    Use this to confirm the server is up before running benchmarks.
    """
    return {"status": "up"}


@app.get("/metrics")
async def metrics():
    """
    Returns live operational metrics computed from a rolling window of the
    last 10,000 write and read operations.

    Latency percentiles:
    - p50  → the median (typical) experience
    - p95  → what 95% of requests see — a good SLA target
    - p99  → what the worst 1% of requests see — the 'tail latency'
    - p999 → the extreme tail — important in high-fan-out distributed systems

    Why measure from before lock acquisition?
    Because the time a request spends *waiting* for the lock IS part of its
    real cost. Measuring only inside the lock would hide write contention.
    """
    return database.db.get_metrics()
