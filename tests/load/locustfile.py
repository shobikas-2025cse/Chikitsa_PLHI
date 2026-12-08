"""Locust load test for staging/local verification: 100 read users + 10 upload users."""

from __future__ import annotations

import os
from locust import HttpUser, between, task

JWT = os.environ.get("LOAD_TEST_JWT", "")
SAMPLE_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"


class ReadUser(HttpUser):
    wait_time = between(0.2, 1.0)
    weight = 10

    @task(3)
    def read_timeline(self) -> None:
        self.client.get(
            "/api/v1/timeline",
            headers={"Authorization": f"Bearer {JWT}"},
            name="/api/v1/timeline",
        )

    @task(1)
    def read_health(self) -> None:
        self.client.get("/health", name="/health")


class UploadUser(HttpUser):
    wait_time = between(1.0, 2.0)
    weight = 1

    @task
    def upload_document(self) -> None:
        self.client.post(
            "/api/v1/documents/upload",
            headers={"Authorization": f"Bearer {JWT}"},
            files={"file": ("load_test.pdf", SAMPLE_PDF, "application/pdf")},
            data={"document_type": "prescription"},
            name="/api/v1/documents/upload",
        )
