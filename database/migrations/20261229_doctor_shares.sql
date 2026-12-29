-- PostgreSQL 14+. Run as the project database owner, after the family migration.
-- Supports a fresh installation and upgrades from the original Stage 9 schema.
begin;
create table if not exists public.doctor_share_sessions (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid not null references public.health_profiles(id) on delete cascade,
  created_by uuid not null references auth.users(id) on delete cascade,
  patient_name text not null,
  token_hash text unique not null check (token_hash ~ '^[0-9a-f]{64}$'),
  permissions jsonb not null check (jsonb_typeof(permissions)='array' and jsonb_array_length(permissions)>0),
  snapshot_data jsonb,
  file_refs jsonb,
  created_at timestamptz not null,
  expires_at timestamptz not null,
  revoked_at timestamptz,
  last_accessed_at timestamptz,
  access_count bigint not null default 0,
  check (expires_at > created_at and expires_at <= created_at + interval '2 hours')
);
alter table public.doctor_share_sessions enable row level security;
revoke all on public.doctor_share_sessions from public, anon, authenticated, service_role;
grant select, insert, update(revoked_at, last_accessed_at, access_count, snapshot_data, file_refs)
  on public.doctor_share_sessions to service_role;
create index if not exists doctor_share_owner on public.doctor_share_sessions(created_by,created_at desc);
create index if not exists doctor_share_profile on public.doctor_share_sessions(profile_id);
create index if not exists doctor_share_expiry on public.doctor_share_sessions(expires_at) where snapshot_data is not null;

-- Require exact agreement between authorized sections and the stored snapshot.
create or replace function public.doctor_share_payload_valid(perms jsonb, payload jsonb)
returns boolean language sql immutable set search_path='' as $$
  select case when jsonb_typeof(perms)='array' and jsonb_typeof(payload)='object' then
    jsonb_array_length(perms) between 1 and 8
    and perms <@ '["basic","labs","prescriptions","history","timeline","comparison","trends","documents"]'::jsonb
    and jsonb_array_length(perms) = (select count(*) from jsonb_object_keys(payload))
    and not exists (
      select 1 from jsonb_each(payload) e
      where not (perms ? e.key) or jsonb_typeof(e.value) <> 'array'
    )
    else false end;
$$;

-- A profile lock serializes inserts with concurrent archive requests.
create or replace function public.check_doctor_share_owner() returns trigger
language plpgsql security definer set search_path='' as $$
begin
  perform 1 from public.health_profiles p
    where p.id=new.profile_id and p.user_id=new.created_by and p.is_archived is false
    for share;
  if not found or not public.doctor_share_payload_valid(new.permissions,new.snapshot_data) then
    raise exception 'Invalid share';
  end if;
  new.expires_at := statement_timestamp() + (new.expires_at - new.created_at);
  new.created_at := statement_timestamp();
  return new;
end $$;
create or replace trigger doctor_share_owner before insert on public.doctor_share_sessions
for each row execute function public.check_doctor_share_owner();

-- Profile updates run under an authenticated role without session table grants.
-- Invalidate in the same transaction, including on a change of ownership.
create or replace function public.revoke_archived_profile_shares() returns trigger
language plpgsql security definer set search_path='' as $$
begin
  update public.doctor_share_sessions
     set revoked_at=coalesce(revoked_at,clock_timestamp()), snapshot_data=null, file_refs=null
   where profile_id=old.id
     and (revoked_at is null or snapshot_data is not null or file_refs is not null);
  return new;
end $$;
create or replace trigger doctor_share_profile_revoke
after update on public.health_profiles for each row
when (new.is_archived is not false or old.user_id is distinct from new.user_id)
execute function public.revoke_archived_profile_shares();

-- Preserve metadata, including for legacy sessions that must fail closed.
update public.doctor_share_sessions s
   set revoked_at=clock_timestamp(), snapshot_data=null, file_refs=null
 where s.revoked_at is null and (
   not exists (select 1 from public.health_profiles p where p.id=s.profile_id
               and p.user_id=s.created_by and p.is_archived is false)
   or (s.expires_at>clock_timestamp()
       and not public.doctor_share_payload_valid(s.permissions,s.snapshot_data))
 );

-- Session payloads can be cleared but never replaced or reactivated.
create or replace function public.guard_doctor_share_update() returns trigger
language plpgsql set search_path='' as $$
begin
  if (old.revoked_at is not null and new.revoked_at is distinct from old.revoked_at)
     or (new.snapshot_data is not null and new.snapshot_data is distinct from old.snapshot_data)
     or (new.file_refs is not null and new.file_refs is distinct from old.file_refs)
     or new.permissions is distinct from old.permissions
     or new.expires_at is distinct from old.expires_at
     or new.profile_id is distinct from old.profile_id
     or new.created_by is distinct from old.created_by
     or new.token_hash is distinct from old.token_hash then
    raise exception 'Invalid share update';
  end if;
  return new;
end $$;
create or replace trigger doctor_share_guard before update on public.doctor_share_sessions
for each row execute function public.guard_doctor_share_update();

create or replace function public.read_doctor_share(digest_hex text, purpose text, file_id uuid default null)
returns jsonb language plpgsql set search_path='' as $$
declare
  s public.doctor_share_sessions;
  ref jsonb;
  checked_at timestamptz;
begin
  if purpose is null or purpose not in ('resolve','status','file')
     or (purpose='file') <> (file_id is not null) then
    return null;
  end if;

  -- Serialize with revocation and concurrent visits before checking the clock.
  select * into s from public.doctor_share_sessions where token_hash=digest_hex for update;
  if not found or s.revoked_at is not null or s.snapshot_data is null
     or not exists (
       select 1 from public.health_profiles p where p.id=s.profile_id
         and p.user_id=s.created_by and p.is_archived is false
     ) or not public.doctor_share_payload_valid(s.permissions,s.snapshot_data) then
    return null;
  end if;

  if purpose='file' then
    ref := s.file_refs -> (file_id::text);
    if not (s.permissions ? 'documents') or ref is null
       or not (s.snapshot_data->'documents' @> jsonb_build_array(jsonb_build_object('id',file_id::text)))
       or not exists (
         select 1 from public.medical_documents d where d.id=file_id
           and d.profile_id=s.profile_id and d.storage_path=ref->>'path'
           and d.extraction_status in ('confirmed','complete')
           and d.storage_path ~* ('^' || s.created_by::text || '/' || file_id::text || '\.(pdf|png|jpe?g|webp)$')
       ) then return null; end if;
  end if;

  checked_at := clock_timestamp();
  if s.expires_at<=checked_at then return null; end if;
  if purpose='file' then return ref; end if;
  if purpose='resolve' then
    update public.doctor_share_sessions set access_count=access_count+1,last_accessed_at=checked_at
      where id=s.id;
    return jsonb_build_object('expires_at',s.expires_at,'server_time',checked_at,
                              'created_at',s.created_at,'snapshot',s.snapshot_data);
  end if;
  return jsonb_build_object('expires_at',s.expires_at,'server_time',checked_at);
end $$;

create or replace function public.cleanup_doctor_shares() returns void
language sql set search_path='' as $$
  update public.doctor_share_sessions set snapshot_data=null,file_refs=null
  where (snapshot_data is not null or file_refs is not null)
    and (revoked_at is not null or expires_at<=now());
$$;

revoke execute on function public.read_doctor_share(text,text,uuid),public.cleanup_doctor_shares(),
  public.doctor_share_payload_valid(jsonb,jsonb),public.check_doctor_share_owner(),
  public.revoke_archived_profile_shares(),public.guard_doctor_share_update()
  from public,anon,authenticated;
grant execute on function public.read_doctor_share(text,text,uuid),public.cleanup_doctor_shares(),
  public.doctor_share_payload_valid(jsonb,jsonb) to service_role;
select public.cleanup_doctor_shares();
commit;
