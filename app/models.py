from pydantic import BaseModel, ConfigDict
from datetime import datetime

class LogEntry(BaseModel):
    timestamp: datetime
    serviceName: str
    hostId: str
    logMessage: str
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "timestamp": "2026-03-12T01:48:34Z",
                "serviceName": "auth-service",
                "hostId": "host-1",
                "logMessage": "Login successful for user id 123"
            }
        }
    )
