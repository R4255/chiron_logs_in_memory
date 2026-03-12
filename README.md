# In-Memory Log Ingestion System

Build an application that stores logs in-memory and supports continuous log ingestion & queries across multiple microservices simultaneously.

## Features
- Complete in-memory storage (No external databases)
- Support concurrent asynchronous clients
- Fast indexed querying for `serviceName`, `hostId`, or both

## Project Structure
```text
.
├── app
│   ├── database.py   # State management (singleton classes running the thread-safe dict indexes)
│   ├── main.py       # FastAPI application, route defs, business logic
│   └── models.py     # Pydantic schemas validating fields
├── tests
│   └── test_main.py  # End-To-End Pytest coverage ensuring specs & concurrency match rules
├── requirements.txt  # Project PIP dependencies
└── README.md
```

## Assumptions
1. **Memory Limitations**: Given the problem is restricted to in-memory, we assume the machine hosting this Node has enough RAM to hold the log entries for however long the system runs.
2. **Concurrent Safety**: `asyncio.Lock` is used during both log ingestions (appends) and queries (reads) to ensure strict concurrency isolation. While Python's `asyncio` runs on a single thread and operations like `append()` do not yield control back to the event loop, explicitly acquiring an `asyncio.Lock` guarantees atomicity and shows an intentional, thread-safe architectural design that prevents data corruption or dirty reads.
3. **Data Retrieval Time Complexity**: Since requests arrive at any chronological rate (out-of-batch sequences expected from standard multi-threaded network environments), performing `Binary Search (Bisect)` insertion directly onto the lists was avoided simply due to performance decay if heavy scaling pushes random sequences (`O(N)` list shifts under worst case). Instead, logs index perfectly down `serviceName`, `hostId`, and `(serviceName, hostId)`. The application lazily yields an exact `Target List` bucket subset of `O(1)` scope, followed by an immediate basic linear iteration `O(K)` (`K`=bucket subset len) which finishes incredibly quickly for an array in native python.

## Design & Architectural Decisions
1. **Framework Choice**: FastAPI due to it being inherently async, fast, highly readable, and providing free input validations using `Pydantic`.
2. **Indexing**: Instead of pushing to a single global flat structure causing an `O(total_logs)` brute search everywhere, the `InMemoryLogDB` splits into multiple Python default-dictionaries caching logs via `services` alone, `hosts` alone, and combinational `(service, host)` tuples immediately. 
3. **Threading Model**: Python Asyncio event loop single-thread concurrency.

## Running the Application
**Requirements:** Python 3.9+ 

1. Install all dependencies:
```bash
pip install -r requirements.txt
```

2. Start the local `uvicorn` instance serving FastAPI components:
```bash
uvicorn app.main:app --reload --port 8000
```

3. Swagger interactive UI API can be found gracefully handled at: 
[http://localhost:8000/docs](http://localhost:8000/docs)

## Sample Testing / Interactions

### Using cURL to perform concurrent submissions
*Terminal 1 - Ingest:*
```bash
curl -X POST "http://localhost:8000/logs" \
-H "Content-Type: application/json" \
-d '{"timestamp": "2023-11-13T12:05:00Z", "serviceName": "auth-service", "hostId": "host-A", "logMessage": "Login initiated"}'
```

*Terminal 2 - Ingest:*
```bash
curl -X POST "http://localhost:8000/logs" \
-H "Content-Type: application/json" \
-d '{"timestamp": "2023-11-13T12:15:00Z", "serviceName": "auth-service", "hostId": "host-A", "logMessage": "Token verified"}'
```

### Querying logs exactly
*By specific Service & boundaries:*
```bash
curl -G "http://localhost:8000/logs" \
--data-urlencode "startTime=2023-11-13T12:00:00Z" \
--data-urlencode "endTime=2023-11-13T13:00:00Z" \
--data-urlencode "serviceName=auth-service"
```

## Running Units Tests

To prove logic functions fully against constraints limits, navigate back to roots and run `pytest`:
```bash
pytest
```
*Note this requires `pytest` and `httpx` installed within pip locally (`pip install -r requirements.txt`).*
