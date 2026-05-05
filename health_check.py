"""Basic service reachability checks for local FMAP stack."""

from __future__ import annotations

import socket
from dataclasses import dataclass


@dataclass(frozen=True)
class ServiceCheck:
    name: str
    host: str
    port: int


SERVICES: list[ServiceCheck] = [
    ServiceCheck(name="zookeeper", host="localhost", port=2181),
    ServiceCheck(name="kafka", host="localhost", port=29092),
    ServiceCheck(name="minio-api", host="localhost", port=9000),
    ServiceCheck(name="minio-console", host="localhost", port=9001),
    ServiceCheck(name="spark-master-ui", host="localhost", port=8080),
    ServiceCheck(name="airflow-web", host="localhost", port=8081),
    ServiceCheck(name="metabase", host="localhost", port=3000),
]


def is_port_open(host: str, port: int, timeout_seconds: float = 2.0) -> bool:
    """Return True if TCP host:port accepts a connection within timeout."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout_seconds)
        return sock.connect_ex((host, port)) == 0


def run_health_checks() -> int:
    """Run all checks and return shell-friendly status code."""
    failed_services: list[str] = []

    print("Financial Market Analytics Platform health check\n")
    for service in SERVICES:
        ok = is_port_open(service.host, service.port)
        status = "OK" if ok else "FAILED"
        print(f"[{status}] {service.name} ({service.host}:{service.port})")
        if not ok:
            failed_services.append(service.name)

    if failed_services:
        print("\nUnhealthy services:", ", ".join(failed_services))
        return 1

    print("\nAll configured services are reachable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_health_checks())
