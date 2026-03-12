from fastapi import FastAPI, Query, HTTPException, status
from typing import List, Optional
from datetime import datetime
from pydantic import ValidationError

from .models import LogEntry
from .database import db

app = FastAPI(
    title="In-Memory Log Ingestion System",
    description="A concurrent and efficient fast API layer to store and query logs in-memory."
)

@app.post("/logs", status_code=status.HTTP_201_CREATED, response_model=LogEntry)
async def ingest_log(log: LogEntry):
    """
    Ingest a new log entry into the system. Support continuous concurrent ingestion.
    """
    await db.add_log(log)
    return log


@app.get("/logs", response_model=List[LogEntry])
async def query_logs(
    startTime: datetime = Query(..., description="Start of the time interval (ISO 8601 format)"),
    endTime: datetime = Query(..., description="End of the time interval (ISO 8601 format)"),
    serviceName: Optional[str] = Query(None, description="Name of the microservice"),
    hostId: Optional[str] = Query(None, description="Identifier of the host")
):
    """
    Query indexed logs.
    Must support the queries:
    a) By serviceName
    b) By serviceName and hostId
    
    c) By hostId
    """
    if startTime > endTime:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="startTime must be before or equal to endTime"
        )
        
    if not serviceName and not hostId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="At least one parameter among 'serviceName' and 'hostId' must be provided."
        )

    # Note: query time intervals are bounded inclusive according to the logic in db implementation.
    logs = await db.get_logs(
        t1=startTime,
        t2=endTime,
        service_name=serviceName,
        host_id=hostId
    )
    return logs

@app.get("/health")
async def health_check():
    """
    A simple health endpoint.
    """
    return {"status": "up"}
