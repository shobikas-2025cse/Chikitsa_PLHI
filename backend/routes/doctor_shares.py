import logging
import re
import secrets
import time
from contextvars import ContextVar
from datetime import timedelta
from threading import Lock
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from supabase import create_client
from supabase.lib.client_options import SyncClientOptions

from backend.config import get_settings
from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.schemas.doctor_shares import CreateShare, Preview, ShareToken
from backend.services.doctor_share_service import build, digest, now
from backend.services.document_persistence_service import BUCKET

TABLE = "doctor_share_sessions"
META = "id,patient_name,created_at,expires_at,revoked_at,permissions,access_count,last_accessed_at"
Owner = Annotated[dict, Depends(get_authenticated_user)]
Scoped = Annotated[Any, Depends(get_current_user_supabase_client)]

# HTTPX includes PostgREST filters and private Storage paths in INFO messages.
# FastAPI propagates this context to the sync dependencies and endpoint worker.
_private_request = ContextVar("doctor_share_request", default=False)


def _outside_share_request(_record):
    return not _private_request.get()


logging.getLogger("httpx").addFilter(_outside_share_request)


class PrivateRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def private(request: Request):
            context = _private_request.set(True)
            try:
                if get_settings().app_environment == "production" and request.url.scheme != "https":
                    raise HTTPException(403)
                response = await handler(request)
            except RequestValidationError:
                response = JSONResponse({"detail": "Invalid sharing request"}, 422)
            except HTTPException as exc:
                response = JSONResponse({"detail": "Sharing unavailable"}, exc.status_code)
            except Exception:
                # Do not forward provider errors, record contents or request bodies.
                response = JSONResponse({"detail": "Sharing unavailable"}, 503)
            finally:
                _private_request.reset(context)
            response.headers.update({"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer",
                                     "X-Content-Type-Options": "nosniff"})
            return response
        return private


router = APIRouter(prefix="/doctor-shares", tags=["doctor sharing"], route_class=PrivateRoute)


def server():
    settings = get_settings()
    key = settings.doctor_share_service_role_key
    if not key:
        raise HTTPException(503)
    return create_client(settings.supabase_url, key.get_secret_value(),
                         options=SyncClientOptions(persist_session=False, auto_refresh_token=False))


@router.get("/options/{profile_id}")
def options(profile_id: UUID, user: Owner, client: Scoped):
    return build(client, user["id"], profile_id)


@router.post("", status_code=201)
def create(body: CreateShare, user: Owner, client: Scoped):
    name, snapshot, refs = build(client, user["id"], body.profile_id, body)
    token = secrets.token_urlsafe(32)
    start = now()
    row = {"profile_id": str(body.profile_id), "created_by": user["id"], "patient_name": name,
           "created_at": start.isoformat(), "expires_at": (start + timedelta(minutes=body.duration)).isoformat(),
           "permissions": list(snapshot), "snapshot_data": snapshot, "file_refs": refs,
           "token_hash": digest(token.encode())}
    result = server().table(TABLE).insert(row).select("id,created_at,expires_at,permissions").execute()
    item = result.data[0]
    return {"id": item["id"], "created_at": item["created_at"], "expires_at": item["expires_at"],
            "permissions": item["permissions"], "server_time": now(), "token": token}


@router.get("")
def sessions(user: Owner):
    db = server()
    rows = []
    while True:
        page = db.table(TABLE).select(META, count="exact").eq("created_by", user["id"]).order(
            "created_at", desc=True).order("id").range(len(rows), len(rows)+499).execute()
        rows.extend({key: s.get(key) for key in META.split(",")} for s in page.data)
        if not page.data or len(rows) >= page.count:
            break
    return {"sessions": rows, "server_time": now()}


@router.post("/{share_id}/revoke")
def revoke(share_id: UUID, user: Owner):
    rows = server().table(TABLE).update({
        "revoked_at": now().isoformat(), "snapshot_data": None, "file_refs": None
    }).eq("id", str(share_id)).eq("created_by", user["id"]).is_("revoked_at", "null").select("id").execute()
    if not rows.data:
        raise HTTPException(404)
    return {"revoked": True}


_windows = {}
_lock = Lock()


def throttle(request: Request):
    key = request.client.host if request.client else "unknown"
    minute = int(time.monotonic() // 60)
    with _lock:
        if len(_windows) >= 10000:
            for addr, entry in list(_windows.items()):
                if entry[0] != minute:
                    del _windows[addr]
            if key not in _windows and len(_windows) >= 10000:
                raise HTTPException(429)
        bucket, hits = _windows.get(key, (minute, 0))
        hits = hits if bucket == minute else 0
        if hits >= 90:
            raise HTTPException(429)
        _windows[key] = minute, hits + 1


def access(body, purpose, db, file_id=None):
    token = body.token.get_secret_value()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise HTTPException(403)
    result = db.rpc("read_doctor_share", {
        "digest_hex": digest(token.encode()), "purpose": purpose, "file_id": file_id
    }).execute().data
    if not result:
        raise HTTPException(403)
    return result


@router.post("/resolve", dependencies=[Depends(throttle)])
def resolve(body: ShareToken):
    return access(body, "resolve", server())


@router.post("/status", dependencies=[Depends(throttle)])
def check(body: ShareToken):
    return access(body, "status", server())


@router.post("/preview", dependencies=[Depends(throttle)])
def preview(body: Preview):
    db = server()
    ref = access(body, "file", db, str(body.document_id))
    data = db.storage.from_(BUCKET).download(ref["path"])
    if digest(data) != ref["sha256"]:
        raise HTTPException(403)
    # A profile, document or session can change while Storage is responding.
    if access(body, "file", db, str(body.document_id)) != ref:
        raise HTTPException(403)
    for magic, mime in [(b"%PDF-", "application/pdf"), (b"\xff\xd8\xff", "image/jpeg"),
                        (b"\x89PNG\r\n\x1a\n", "image/png"), (b"RIFF", "image/webp")]:
        if data.startswith(magic) and (magic != b"RIFF" or data[8:12] == b"WEBP"):
            return Response(data, media_type=mime, headers={"Content-Disposition": "inline"})
    raise HTTPException(415)
