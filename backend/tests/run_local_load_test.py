"""Run a real local concurrent load benchmark (100 concurrent read users + 10 concurrent uploads)."""

from __future__ import annotations

import asyncio
import statistics
import time
import uuid

import httpx

from backend.config import Settings, get_settings
from backend.dependencies import get_extractor, get_store
from backend.main import create_app
from backend.security import rate_limiter
from backend.services.store import InMemoryStore
from backend.tests.conftest import TEST_JWT_SECRET, FakeGeminiExtractor, make_jwt

SAMPLE_PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


async def main() -> None:
    rate_limiter.reset()
    settings = Settings(
        app_env="test",
        allowed_origins="https://app.chikitsa.in",
        supabase_jwt_secret=TEST_JWT_SECRET,
        rate_limit_upload_per_minute=200,
        rate_limit_api_per_minute=2000,
        daily_ai_quota_per_user=100,
    )
    store = InMemoryStore()
    extractor = FakeGeminiExtractor()
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_extractor] = lambda: extractor

    transport = httpx.ASGITransport(app=app)
    read_latencies_ms: list[float] = []
    upload_latencies_ms: list[float] = []
    read_errors = 0
    upload_errors = 0

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Prepare 10 distinct synthetic users with active consent for concurrent uploads
        upload_users = [str(uuid.uuid4()) for _ in range(10)]
        for uid in upload_users:
            hdr = {"Authorization": f"Bearer {make_jwt(uid)}"}
            for ctype in ("document_upload", "ai_processing"):
                await client.post(
                    "/api/v1/privacy/consent",
                    headers=hdr,
                    json={
                        "consent_type": ctype,
                        "consent_version": "2026-12-01-v1",
                        "privacy_policy_version": "2026-12-01-v1",
                        "terms_version": "2026-12-01-v1",
                        "granted": True,
                        "purpose": "Load benchmark consent",
                        "ai_provider_disclosed": True,
                    },
                )

        read_users = [str(uuid.uuid4()) for _ in range(100)]

        async def do_read(uid: str) -> None:
            nonlocal read_errors
            t0 = time.perf_counter()
            resp = await client.get(
                "/api/v1/timeline", headers={"Authorization": f"Bearer {make_jwt(uid)}"}
            )
            read_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if resp.status_code != 200:
                read_errors += 1

        async def do_upload(uid: str) -> None:
            nonlocal upload_errors
            t0 = time.perf_counter()
            resp = await client.post(
                "/api/v1/documents/upload",
                headers={"Authorization": f"Bearer {make_jwt(uid)}"},
                files={"file": ("rx.pdf", SAMPLE_PDF, "application/pdf")},
                data={"document_type": "prescription"},
            )
            upload_latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if resp.status_code != 202:
                upload_errors += 1

        await asyncio.gather(
            *(do_read(u) for u in read_users),
            *(do_upload(u) for u in upload_users),
        )

    print(
        f"READ (100 concurrent): p50={statistics.median(read_latencies_ms):.2f}ms "
        f"p95={percentile(read_latencies_ms, 95):.2f}ms errors={read_errors}"
    )
    print(
        f"UPLOAD (10 concurrent): p50={statistics.median(upload_latencies_ms):.2f}ms "
        f"p95={percentile(upload_latencies_ms, 95):.2f}ms errors={upload_errors}"
    )


if __name__ == "__main__":
    asyncio.run(main())
