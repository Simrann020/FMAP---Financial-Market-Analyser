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

echo "Running Polygon Kafka producer..."
if ! python -c "import confluent_kafka" >/dev/null 2>&1; then
  echo "Installing missing Python dependencies from requirements.txt..."
  python -m pip install -r requirements.txt
fi

export PYTHONPATH="${PWD}:${PYTHONPATH:-}"

python -m ingestion.producer
