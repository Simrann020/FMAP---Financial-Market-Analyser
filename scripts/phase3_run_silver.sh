#!/usr/bin/env bash
set -euo pipefail

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
else
  echo ".env file not found. Run: cp .env.example .env"
  exit 1
fi

echo "Running silver cleaning + GE gate (writes only if validations pass)..."

docker compose exec -T spark bash -lc "mkdir -p /tmp/pip-cache /tmp/gx-site /tmp/.ivy2/cache /tmp/.ivy2/jars && \
  export PIP_CACHE_DIR=/tmp/pip-cache && \
  pip install --quiet --disable-pip-version-check --no-cache-dir --target /tmp/gx-site \
    'great-expectations==1.1.0' requests && \
  export PYTHONPATH=/tmp/gx-site:/opt/fmap && cd /opt/fmap && /opt/spark/bin/spark-submit \
  --master 'local[*]' \
  --packages io.delta:delta-spark_2.12:3.1.0,org.apache.hadoop:hadoop-aws:3.3.4 \
  --conf spark.jars.ivy=/tmp/.ivy2 \
  --conf spark.hadoop.fs.s3a.endpoint=http://minio:9000 \
  --conf spark.hadoop.fs.s3a.path.style.access=true \
  --conf spark.hadoop.fs.s3a.connection.ssl.enabled=false \
  --conf spark.hadoop.fs.s3a.access.key='${MINIO_ROOT_USER}' \
  --conf spark.hadoop.fs.s3a.secret.key='${MINIO_ROOT_PASSWORD}' \
  pipeline/silver_clean.py"
