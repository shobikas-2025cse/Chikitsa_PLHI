from functools import lru_cache
from supabase import Client, create_client
from supabase.lib.client_options import SyncClientOptions

from backend.config import get_settings


@lru_cache
def get_supabase_client() -> Client:
    """Shared public-key client for Auth verification and non-user-scoped tasks."""
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_anon_key)


def get_user_scoped_supabase_client(access_token: str) -> Client:
    """Create a client whose PostgREST requests carry this user's access token.

    Use this for user-owned data so Supabase RLS evaluates `auth.uid()` as the
    authenticated user. Never use a service-role key for user-scoped requests.
    """
    settings = get_settings()
    # Storage has its own request headers; setting PostgREST auth alone does not
    # propagate the user's JWT to Storage requests.
    options = SyncClientOptions(
        headers={"Authorization": f"Bearer {access_token}"},
        persist_session=False,
        auto_refresh_token=False,
    )
    return create_client(settings.supabase_url, settings.supabase_anon_key, options=options)
