#!/usr/bin/env bash
# seed_and_show.sh
# Ingests 200 logs spread across 4 services & 3 hosts, then shows /metrics.
# Make sure the server is running: uvicorn app.main:app --reload --port 8000

BASE="http://localhost:8000"
SERVICES=("auth-service" "payment-service" "inventory-service" "notification-service")
HOSTS=("host-A" "host-B" "host-C")
MESSAGES=("Request received" "Processing started" "DB query executed" "Cache hit" "Response sent" "Error occurred" "Retry attempt" "Timeout detected")

echo "============================================="
echo " Seeding 200 logs into the server..."
echo "============================================="

for i in $(seq 1 200); do
  # Pick random service, host, message
  SERVICE=${SERVICES[$((RANDOM % 4))]}
  HOST=${HOSTS[$((RANDOM % 3))]}
  MSG=${MESSAGES[$((RANDOM % 8))]}
  # Generate a timestamp spread across a 6-hour window
  MINUTE=$(printf "%02d" $((RANDOM % 360)))
  HOUR=$(( MINUTE / 60 ))
  MIN=$(( MINUTE % 60 ))
  TS="2024-06-01T$(printf "%02d" $HOUR):$(printf "%02d" $MIN):00Z"

  curl -s -o /dev/null -X POST "$BASE/logs" \
    -H "Content-Type: application/json" \
    -d "{\"timestamp\": \"$TS\", \"serviceName\": \"$SERVICE\", \"hostId\": \"$HOST\", \"logMessage\": \"$MSG\"}"
done

echo "Done! Ingested 200 logs."
echo ""

echo "============================================="
echo " /metrics — Latency Percentiles"
echo "============================================="
curl -s "$BASE/metrics" | python3 -m json.tool

echo ""
echo "============================================="
echo " Sample Query: auth-service logs (full range)"
echo "============================================="
RESULT=$(curl -s -G "$BASE/logs" \
  --data-urlencode "startTime=2024-06-01T00:00:00Z" \
  --data-urlencode "endTime=2024-06-01T06:00:00Z" \
  --data-urlencode "serviceName=auth-service")
COUNT=$(echo "$RESULT" | python3 -c "import sys,json; print(len(json.load(sys.stdin)))")
echo "auth-service logs returned: $COUNT"

echo ""
echo "============================================="
echo " Sample Query: host-A logs (full range)"
echo "============================================="
RESULT=$(curl -s -G "$BASE/logs" \
  --data-urlencode "startTime=2024-06-01T00:00:00Z" \
  --data-urlencode "endTime=2024-06-01T06:00:00Z" \
  --data-urlencode "hostId=host-A")
COUNT=$(echo "$RESULT" | python3 -c "import sys,json; print(len(json.load(sys.stdin)))")
echo "host-A logs returned: $COUNT"

echo ""
echo "============================================="
echo " Sample Query: payment-service + host-B"
echo "============================================="
RESULT=$(curl -s -G "$BASE/logs" \
  --data-urlencode "startTime=2024-06-01T00:00:00Z" \
  --data-urlencode "endTime=2024-06-01T06:00:00Z" \
  --data-urlencode "serviceName=payment-service" \
  --data-urlencode "hostId=host-B")
COUNT=$(echo "$RESULT" | python3 -c "import sys,json; print(len(json.load(sys.stdin)))")
echo "payment-service + host-B logs returned: $COUNT"

echo ""
echo "============================================="
echo " /metrics — Final state after reads"
echo "============================================="
curl -s "$BASE/metrics" | python3 -m json.tool

echo ""
echo "All done! Check X-Response-Time-Ms header with:"
echo "  curl -v -G \"$BASE/logs\" --data-urlencode \"startTime=2024-06-01T00:00:00Z\" --data-urlencode \"endTime=2024-06-01T06:00:00Z\" --data-urlencode \"serviceName=auth-service\" 2>&1 | grep X-Response"
