import requests
import time
import argparse
from datetime import datetime, timezone
import random

API_URL = "http://localhost:8000/logs"

MESSAGES = [
    "Processing request started",
    "Database query executed in 45ms",
    "User authentication failed",
    "Cache miss - fetching from DB",
    "Connection timeout",
    "Request completed successfully",
    "Writing to temporary file",
    "Memory usage warning"
]

def generate_log(service_name, host_id):
    return {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "serviceName": service_name,
        "hostId": host_id,
        "logMessage": random.choice(MESSAGES)
    }

def send_log(log_data):
    try:
        response = requests.post(API_URL, json=log_data)
        if response.status_code == 201:
            print(f"[{log_data['timestamp']}] ✅ Sent log from {log_data['serviceName']} ({log_data['hostId']}): {log_data['logMessage']}")
        else:
            print(f"❌ Failed to ingest log. Status Code: {response.status_code}")
            print(response.json())
    except requests.exceptions.ConnectionError:
        print(f"🚨 Connection Error: Ensure FastAPI server is running at {API_URL}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Microservice Log Generator")
    parser.add_argument("--service", type=str, required=True, help="Name of the microservice (e.g., auth-service)")
    parser.add_argument("--host", type=str, required=True, help="Host ID where this service is running (e.g., host-1)")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between logs")
    
    args = parser.parse_args()

    print(f"🚀 Starting Microservice Node: {args.service} on {args.host}")
    print(f"📡 Pushing logs to {API_URL} every {args.interval} seconds")
    print("Press Ctrl+C to stop.\n")
    
    try:
        while True:
            log = generate_log(args.service, args.host)
            send_log(log)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print(f"\n⏹️  {args.service} stopped gracefully.")
