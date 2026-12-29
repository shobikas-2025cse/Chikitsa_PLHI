import logging
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from backend.dependencies.auth import get_authenticated_user, get_current_user_supabase_client
from backend.main import app
from backend.routes import doctor_shares as route
from backend.tests.test_family_profiles import _Query, _Response, USER_A, USER_B
from backend.tests.test_multi_report_comparison import _setup_multi_report_fixture

BASE = "/api/v1/doctor-shares"


@pytest.fixture
def shares(client, monkeypatch):
    db, mother, father, ids, _, pending, other, _ = _setup_multi_report_fixture()
    db.tables["health_profiles"][1]["relationship"] = "self"
    db.tables["health_profiles"][0]["clinical_notes"] = "private"
    for d in db.tables["medical_documents"]:
        d["storage_path"] = f"{USER_A}/{d['id']}.pdf"
    db.tables["health_records"].append(dict(db.tables["health_records"][0], test_name="secret", verified=False))
    sessions = db.tables[route.TABLE] = []
    monkeypatch.setattr(_Query, "order", lambda self, *a, **kw: self, raising=False)
    monkeypatch.setattr(_Query, "is_", lambda self, k, v: self.eq(k, None), raising=False)
    monkeypatch.setattr(route, "server", lambda: db)
    monkeypatch.setattr(route, "_windows", {})
    db.storage = SimpleNamespace(from_=lambda bucket: db)
    db.download = lambda path: b"%PDF-synthetic"

    def read(name, args):
        assert name == "read_doctor_share"
        for row in sessions:
            if (row["token_hash"] == args["digest_hex"] and not row.get("revoked_at")
                    and datetime.fromisoformat(row["expires_at"]) > route.now()):
                if args["purpose"] == "file":
                    return row["file_refs"].get(args["file_id"])
                result = {"expires_at": row["expires_at"], "server_time": route.now()}
                if args["purpose"] == "resolve":
                    result["snapshot"] = row["snapshot_data"]
                    row["access_count"] = row.get("access_count", 0) + 1
                return result
    db.rpc = lambda name, args: SimpleNamespace(execute=lambda: _Response(read(name, args)))
    app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_A}
    app.dependency_overrides[get_current_user_supabase_client] = lambda: db

    def create(**kw):
        return client.post(BASE, json={"profile_id": mother, "authorized": True, "permissions": ["basic"], **kw})

    return SimpleNamespace(**locals())


def test_login_required(client):
    assert client.post(BASE, json={}).status_code == 401
    assert client.get(BASE).status_code == 401


def test_rate_limit_and_redaction(shares, monkeypatch):
    monkeypatch.setattr(route, "_windows", {"testclient": (int(route.time.monotonic() // 60), 90)})
    response = shares.client.post(BASE + "/resolve", json={"token": "secret"})
    assert response.status_code == 429
    assert response.headers["referrer-policy"] == "no-referrer"
    route._windows.clear()
    response = shares.client.post(BASE + "/resolve", json={"token": {"bad": "secret"}})
    assert response.status_code == 422 and "secret" not in response.text


def test_scoped_creation(shares):
    s = shares
    assert s.create(profile_id=s.db.tables["health_profiles"][2]["id"]).status_code == 404
    for bad in (dict(permissions=[]), dict(authorized=False), dict(duration=121),
                dict(permissions=["chat"]), dict(document_ids=s.ids)):
        assert s.create(**bad).status_code == 422
    tokens = set()
    for pid, name in [(s.father, "Sethu"), (s.mother, "Karthiyayini"), (s.mother, "Karthiyayini")]:
        res = s.create(profile_id=pid)
        assert res.status_code == 201
        assert "no-store" in res.headers["cache-control"] and "token_hash" not in res.text
        token = res.json()["token"]
        tokens.add(token)
        assert token not in str(s.sessions)
        view = s.client.post(BASE + "/resolve", json={"token": token}).json()["snapshot"]
        assert list(view) == ["basic"] and view["basic"][0]["Patient"] == name
        assert "private" not in str(view)
    assert len(tokens) == 3


def test_projection_and_snapshot(shares):
    s = shares
    assert "comparison" in s.client.get(BASE + "/options/" + s.mother).json()["permissions"]
    payload = {"token": s.create(permissions=["labs", "comparison", "trends", "timeline"]).json()["token"]}
    before = s.client.post(BASE + "/resolve", json=payload).json()["snapshot"]
    assert before["comparison"] and before["trends"] and before["labs"]
    for forbidden in ["secret", "private", "Karthiyayini", "Sethu", "profile_id", "storage_path", "extracted_data"]:
        assert forbidden not in str(before)
    new = str(uuid4())
    s.db.tables["medical_documents"].append(dict(s.db.tables["medical_documents"][0], id=new))
    s.db.tables["health_records"].append(dict(s.db.tables["health_records"][0], document_id=new, test_name="new"))
    assert s.client.post(BASE + "/resolve", json=payload).json()["snapshot"] == before


def test_expiry_and_revocation(shares):
    s = shares
    for invalid in ["invalid", "x"*43]:
        response = s.client.post(BASE + "/resolve", json={"token": invalid})
        assert response.status_code == 403 and invalid not in response.text
    first = s.create(duration=15).json()
    token = {"token": first["token"]}
    assert s.client.post(BASE + "/status", json=token).status_code == 200
    assert not s.sessions[0].get("access_count")
    s.sessions[0]["expires_at"] = "2000-01-01T00:00:00Z"
    assert s.client.post(BASE + "/resolve", json=token).status_code == 403
    second = s.create().json()
    url = BASE + "/" + second["id"] + "/revoke"
    listing = s.client.get(BASE)
    assert listing.status_code == 200 and "snapshot" not in listing.text and "token" not in listing.text
    app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_B}
    assert s.client.post(url).status_code == 404
    assert not s.client.get(BASE).json()["sessions"]
    app.dependency_overrides[get_authenticated_user] = lambda: {"id": USER_A}
    assert s.client.post(url).status_code == 200
    assert s.sessions[1]["snapshot_data"] is None
    assert s.client.post(BASE + "/resolve", json={"token": second["token"]}).status_code == 403


def test_originals(shares):
    s = shares
    for bad in [s.other, s.pending, str(uuid4())]:
        assert s.create(permissions=["documents"], document_ids=[bad]).status_code == 422
    res = s.create(permissions=["documents"], document_ids=s.ids[:1]).json()
    def preview(doc):
        return s.client.post(BASE + "/preview", json={"document_id": doc, "token": res["token"]})
    assert preview(s.ids[0]).content == b"%PDF-synthetic"
    assert preview(s.ids[1]).status_code == 403
    s.db.download = lambda path: b"%PDF-replaced"
    assert preview(s.ids[0]).status_code == 403
    s.client.post(BASE + "/" + res["id"] + "/revoke")
    assert preview(s.ids[0]).status_code == 403


def test_prescription(shares):
    s = shares
    doc = s.db.tables["medical_documents"][0]
    doc.update(document_type="prescription", extracted_data={"provider_name": "Clinic"})
    s.db.tables["prescription_items"] = [
        dict(id=str(uuid4()), document_id=doc["id"], verified=v, medicine_name=name)
        for v, name in [(True, "Example"), (False, "Hidden")]]
    token = s.create(permissions=["prescriptions"]).json()["token"]
    data = s.client.post(BASE+"/resolve", json={"token": token}).json()["snapshot"]
    assert len(data["prescriptions"]) == 1 and data["prescriptions"][0]["Provider"] == "Clinic"
    assert "Hidden" not in str(data)


def test_archived_profile_and_duplicate_permissions(shares):
    s = shares
    assert s.create(permissions=["basic", "basic"]).status_code == 422
    s.db.tables["health_profiles"][0]["is_archived"] = True
    assert s.create().status_code == 404
    assert s.client.get(BASE + "/options/" + s.mother).status_code == 404
    assert not s.sessions


def test_preview_rechecks_file_after_download(shares):
    s = shares
    doc = s.ids[0]
    result = s.create(permissions=["documents"], document_ids=[doc]).json()

    def lose_access(path):
        s.sessions[0]["file_refs"].clear()
        return b"%PDF-synthetic"

    s.db.download = lose_access
    response = s.client.post(BASE + "/preview", json={"token": result["token"], "document_id": doc})
    assert response.status_code == 403
    assert b"%PDF" not in response.content


def test_share_errors_do_not_log_payloads(shares, caplog):
    caplog.set_level("DEBUG")
    s = shares
    token = s.create(permissions=["history"]).json()["token"]
    assert s.client.post(BASE + "/resolve", json={"token": token}).status_code == 200

    def failed(*args):
        logging.getLogger("httpx").info("private-storage-path")
        raise RuntimeError("sensitive-clinical-detail " + token)

    s.db.rpc = failed
    response = s.client.post(BASE + "/resolve", json={"token": token})
    assert response.status_code == 503
    for sensitive in (token, "private-storage-path", "sensitive-clinical-detail", "Clinical notes", "Karthiyayini"):
        assert sensitive not in caplog.text and sensitive not in response.text
    logging.getLogger("httpx").info("outside-share-route")
    assert "outside-share-route" in caplog.text
