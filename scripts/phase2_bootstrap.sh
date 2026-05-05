#!/usr/bin/env bash
set -euo pipefail

# Load project environment variables for this script run.
if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
else
  echo ".env file not found. Run: cp .env.example .env"
  exit 1
fi

echo "Starting core containers..."
docker compose up -d zookeeper kafka minio spark

echo "Ensuring Kafka topics exist..."
docker compose exec -T kafka kafka-topics \
  --bootstrap-server kafka:9092 \
  --create --if-not-exists --topic prices.stocks --partitions 3 --replication-factor 1

docker compose exec -T kafka kafka-topics \
  --bootstrap-server kafka:9092 \
  --create --if-not-exists --topic prices.crypto --partitions 3 --replication-factor 1

echo "Creating MinIO bucket market-lake (idempotent)..."
docker run --rm \
  -e MC_HOST_local="http://${MINIO_ROOT_USER}:${MINIO_ROOT_PASSWORD}@host.docker.internal:9000" \
  minio/mc mb --ignore-existing local/market-lake

echo "Phase 2 bootstrap complete."
