import time
from typing import Annotated

import httpx

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase_auth.errors import (
    AuthApiError,
    AuthError,
    AuthInvalidJwtError,
    AuthRetryableError,
    UserDoesntExist,
)

from backend.supabase_client import get_supabase_client, get_user_scoped_supabase_client

_bearer = HTTPBearer(auto_error=False)


def get_authenticated_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> dict:
    """Validate a Supabase access token with Supabase Auth and return safe identity fields."""
    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials.strip()
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer access token required", headers={"WWW-Authenticate": "Bearer"})
    try:
        auth = get_supabase_client().auth
        try:
            response = auth.get_user(credentials.credentials)
        except (AuthRetryableError, httpx.TransportError, AuthApiError) as error:
            if isinstance(error, AuthApiError) and error.status not in {500, 502, 503, 504}:
                raise
            # Retry only the read-only identity check, never the dashboard action.
            time.sleep(0.25)
            response = auth.get_user(credentials.credentials)
        user = response.user if response is not None else None
    except (AuthInvalidJwtError, UserDoesntExist) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"}) from exc
    except AuthRetryableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service unavailable") from exc
    except AuthApiError as exc:
        if exc.status in {400, 401, 403, 404}:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"}) from exc
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service unavailable") from exc
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service unavailable") from exc
    except Exception as exc:
        # Auth service/network errors must fail closed, but are surfaced as unavailable.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service unavailable") from exc
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"})
    return {"id": str(user.id), "email": user.email}


def get_current_user_supabase_client(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    user: Annotated[dict, Depends(get_authenticated_user)],
):
    """Provide a per-request Supabase client carrying the validated user's JWT for RLS."""
    assert credentials is not None  # validated by get_authenticated_user above
    return get_user_scoped_supabase_client(credentials.credentials)
