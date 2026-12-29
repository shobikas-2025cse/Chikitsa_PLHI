from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from backend.dependencies.auth import get_authenticated_user


@pytest.mark.parametrize("outcome, expected", [("recovered", 200), ("offline", 503), ("invalid", 401)])
def test_auth_retry(outcome, expected):
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="test")
    user = SimpleNamespace(id="verified", email=None)
    with patch("backend.dependencies.auth.get_supabase_client") as client:
        check = client.return_value.auth.get_user
        check.side_effect = {
            "recovered": [httpx.ReadTimeout("timeout"), SimpleNamespace(user=user)],
            "offline": [httpx.ConnectError("offline"), httpx.ConnectError("offline")],
            "invalid": [None],
        }[outcome]
        if expected == 200:
            assert get_authenticated_user(credentials)["id"] == "verified"
        else:
            with pytest.raises(HTTPException) as error:
                get_authenticated_user(credentials)
            assert error.value.status_code == expected
        assert check.call_count == (1 if expected == 401 else 2)
