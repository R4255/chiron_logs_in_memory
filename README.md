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
│   ├── __init__.py
│   ├── database.py       # In-memory log store with multi-index lookups & asyncio
│   ├── main.py           # FastAPI routes, request validation, business logic
│   └── models.py         # Pydantic schema for LogEntry
├── tests
│   ├── __init__.py
│   └── test_main.py      # End-to-end tests covering all query patterns 
├── sample_data.json      # Sample log entries for manual testing
├── requirements.txt
└── README.md
```

## Assumptions
1. **Memory Limitations**: Given the problem is restricted to in-memory, we assume the machine hosting this Node has enough RAM to hold the log entries for however long the system runs.
2. **Concurrent Safety**: `asyncio.Lock` is used during both log ingestions (appends) and queries (reads) to ensure strict concurrency isolation. While Python's `asyncio` runs on a single thread and operations like `append()` do not yield control back to the event loop, explicitly acquiring an `asyncio.Lock` guarantees atomicity and shows an intentional, thread-safe architectural design that prevents data corruption or dirty reads.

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

### Querying logs

**(a) By serviceName between t1 and t2:**
```bash
curl -G "http://localhost:8000/logs" \
--data-urlencode "startTime=2023-11-13T12:00:00Z" \
--data-urlencode "endTime=2023-11-13T13:00:00Z" \
--data-urlencode "serviceName=auth-service"
```

**(b) By serviceName + hostId between t1 and t2:**
```bash
curl -G "http://localhost:8000/logs" \
--data-urlencode "startTime=2023-11-13T12:00:00Z" \
--data-urlencode "endTime=2023-11-13T13:00:00Z" \
--data-urlencode "serviceName=auth-service" \
--data-urlencode "hostId=host-A"
```

**(c) By hostId between t1 and t2:**
```bash
curl -G "http://localhost:8000/logs" \
--data-urlencode "startTime=2023-11-13T12:00:00Z" \
--data-urlencode "endTime=2023-11-13T13:00:00Z" \
--data-urlencode "hostId=host-A"
```

## Sample Test Data / Files
To help with testing and satisfying the assignment requirements, we have included **`sample_data.json`**: An array of sample JSON logs covering different services and hosts. You can use these to understand the structure or manually POST them via tools like Postman or cURL.

## Running Units Tests

To prove logic functions fully against constraints limits, navigate back to roots and run `pytest`:
```bash
pytest
```
*Note this requires `pytest` and `httpx` installed within pip locally (`pip install -r requirements.txt`).*
