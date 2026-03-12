import pytest
from httpx import AsyncClient, ASGITransport
import asyncio
from typing import List

from app.main import app

@pytest.fixture
def anyio_backend():
    return 'asyncio'

@pytest.fixture
async def async_client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

@pytest.mark.anyio
async def test_insert_and_query_logs(async_client: AsyncClient):
    # Insert logs
    log_1 = {
        "timestamp": "2023-10-01T12:00:00Z",
        "serviceName": "auth-service",
        "hostId": "host-1",
        "logMessage": "Login success"
    }

    log_2 = {
        "timestamp": "2023-10-01T13:00:00Z",
        "serviceName": "auth-service",
        "hostId": "host-2",
        "logMessage": "Server restarted"
    }

    log_3 = {
        "timestamp": "2023-10-01T14:00:00Z",
        "serviceName": "payment-service",
        "hostId": "host-1",
        "logMessage": "Payment processed"
    }
    
    # Ingest logs
    res_1 = await async_client.post("/logs", json=log_1)
    assert res_1.status_code == 201

    res_2 = await async_client.post("/logs", json=log_2)
    assert res_2.status_code == 201

    res_3 = await async_client.post("/logs", json=log_3)
    assert res_3.status_code == 201

    # Query 1: Logs of auth-service between 11:00 and 15:00
    query_1 = await async_client.get(
        "/logs",
        params={
            "startTime": "2023-10-01T11:00:00Z",
            "endTime": "2023-10-01T15:00:00Z",
            "serviceName": "auth-service"
        }
    )
    assert query_1.status_code == 200
    data_1 = query_1.json()
    assert len(data_1) == 2
    assert "host-1" in [d["hostId"] for d in data_1]
    assert "host-2" in [d["hostId"] for d in data_1]

    # Query 2: Logs of auth-service from host-1
    query_2 = await async_client.get(
        "/logs",
        params={
            "startTime": "2023-10-01T11:00:00Z",
            "endTime": "2023-10-01T15:00:00Z",
            "serviceName": "auth-service",
            "hostId": "host-1"
        }
    )
    data_2 = query_2.json()
    assert len(data_2) == 1
    assert data_2[0]["logMessage"] == "Login success"

    # Query 3: Logs of host-1
    query_3 = await async_client.get(
        "/logs",
        params={
            "startTime": "2023-10-01T11:00:00Z",
            "endTime": "2023-10-01T15:00:00Z",
            "hostId": "host-1"
        }
    )
    data_3 = query_3.json()
    assert len(data_3) == 2

    # Query 4: Validations error: Exceed time range
    query_4 = await async_client.get(
        "/logs",
        params={
            "startTime": "2023-10-01T15:00:00Z",
            "endTime": "2023-10-01T11:00:00Z",
            "hostId": "host-1"
        }
    )
    assert query_4.status_code == 400

@pytest.mark.anyio
async def test_concurrent_inserts(async_client: AsyncClient):
    import asyncio
    
    async def post_log(i):
        return await async_client.post("/logs", json={
            "timestamp": f"2023-10-02T12:00:{i:02d}Z",
            "serviceName": "concurrent-service",
            "hostId": "host-c",
            "logMessage": f"Message {i}"
        })

    tasks = [post_log(i) for i in range(10)]
    results = await asyncio.gather(*tasks)

    for r in results:
        assert r.status_code == 201

    query = await async_client.get(
        "/logs",
        params={
            "startTime": "2023-10-02T12:00:00Z",
            "endTime": "2023-10-02T12:00:59Z",
            "serviceName": "concurrent-service"
        }
    )
    assert query.status_code == 200
    assert len(query.json()) == 10
