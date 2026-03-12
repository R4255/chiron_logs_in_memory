import asyncio
from typing import List, Optional
from datetime import datetime
from collections import defaultdict
from .models import LogEntry

class InMemoryLogDB:
    def __init__(self):
        # We index logs by specific combinations for fast O(1) subset retrieval
        # then we will do O(K) linear scan filtering on time (K = size of target subset)
        self._by_service = defaultdict(list)
        self._by_host = defaultdict(list)
        self._by_service_host = defaultdict(list)
        
        # Asyncio lock ensures that the append/read happens atomically,
        # which supports correct concurrent log ingestion and queries.
        self._lock = asyncio.Lock()

    async def add_log(self, log: LogEntry):
        async with self._lock:
            # We add the log to the indexes needed for our queries.
            # Append operations in Python are generally fast, O(1).
            self._by_service[log.serviceName].append(log)
            self._by_host[log.hostId].append(log)
            self._by_service_host[(log.serviceName, log.hostId)].append(log)

    async def get_logs(
        self,
        t1: datetime,
        t2: datetime,
        service_name: Optional[str] = None,
        host_id: Optional[str] = None
    ) -> List[LogEntry]:
        
        async with self._lock:
            # Select the most restrictive subset based on given index keys
            if service_name and host_id:
                target_logs = self._by_service_host.get((service_name, host_id), [])
            elif service_name:
                target_logs = self._by_service.get(service_name, [])
            elif host_id:
                target_logs = self._by_host.get(host_id, [])
            else:
                target_logs = []

            # Perform the time-based filtering.
            # We do a linear scan since logs can technically arrive out-of-order 
            # (especially in distributed microservices environments).
            # If we guarantee monotonic insertions, we could use binary search (bisect).
            filtered_logs = [log for log in target_logs if t1 <= log.timestamp <= t2]
            return filtered_logs

# Singleton instance of the DB
db = InMemoryLogDB()
