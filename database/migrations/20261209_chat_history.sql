-- Phase 6: persistent Personal Health Copilot chat history.
-- Apply manually only after reviewing and approving this migration.

create table public.chat_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users(id) on delete cascade,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table public.chat_messages (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null
        references public.chat_sessions(id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null check (length(btrim(content)) > 0),
    sources jsonb not null default '[]'::jsonb
        check (jsonb_typeof(sources) = 'array'),
    created_at timestamptz not null default now()
);

create index chat_sessions_user_updated_idx
    on public.chat_sessions (user_id, updated_at desc, id desc);

create index chat_messages_session_created_idx
    on public.chat_messages (session_id, created_at asc, id asc);

alter table public.chat_sessions enable row level security;
alter table public.chat_messages enable row level security;

-- Do not rely on project-wide default privileges for newly created tables.
revoke all privileges on table public.chat_sessions
    from public, anon, authenticated, service_role;
revoke all privileges on table public.chat_messages
    from public, anon, authenticated, service_role;

-- Session CRUD is required by the API. UPDATE is also required by the
-- SECURITY INVOKER persistence RPC's row lock and the message timestamp trigger.
grant select, insert, update, delete on public.chat_sessions to authenticated;
-- Messages are read and inserted through persist_chat_turn. Parent-session
-- deletion removes them through the FK cascade, so direct DELETE is unnecessary.
grant select, insert on public.chat_messages to authenticated;

create policy chat_sessions_owner_all
    on public.chat_sessions
    for all to authenticated
    using (user_id = (select auth.uid()))
    with check (user_id = (select auth.uid()));

create policy chat_messages_owner_select
    on public.chat_messages
    for select to authenticated
    using (
        exists (
            select 1
            from public.chat_sessions s
            where s.id = session_id
              and s.user_id = (select auth.uid())
        )
    );

create policy chat_messages_owner_insert
    on public.chat_messages
    for insert to authenticated
    with check (
        exists (
            select 1
            from public.chat_sessions s
            where s.id = session_id
              and s.user_id = (select auth.uid())
        )
    );

create policy chat_messages_owner_delete
    on public.chat_messages
    for delete to authenticated
    using (
        exists (
            select 1
            from public.chat_sessions s
            where s.id = session_id
              and s.user_id = (select auth.uid())
        )
    );

-- Advance the parent session timestamp whenever either turn message is inserted.
create or replace function public.bump_chat_session_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $function$
begin
    update public.chat_sessions
       set updated_at = greatest(updated_at + interval '1 microsecond', new.created_at)
     where id = new.session_id;
    return new;
end;
$function$;

create trigger chat_messages_bump_session_timestamp
    after insert on public.chat_messages
    for each row execute function public.bump_chat_session_updated_at();

-- One SECURITY INVOKER RPC inserts both messages in a single transaction.
-- The session row lock serializes turns for a session, and auth.uid() plus RLS
-- independently enforce ownership. The two explicit timestamps preserve order.
create or replace function public.persist_chat_turn(
    p_session_id uuid,
    p_user_content text,
    p_assistant_content text,
    p_sources jsonb default '[]'::jsonb
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $function$
declare
    v_user_id uuid;
    v_user_created_at timestamptz;
    v_assistant_created_at timestamptz;
    v_session_id uuid;
    v_user_message public.chat_messages%rowtype;
    v_assistant_message public.chat_messages%rowtype;
begin
    v_user_id := auth.uid();
    if v_user_id is null then
        raise exception 'Authentication required' using errcode = '28000';
    end if;
    if p_user_content is null or length(btrim(p_user_content)) = 0
       or p_assistant_content is null or length(btrim(p_assistant_content)) = 0 then
        raise exception 'Message content must not be blank' using errcode = '22023';
    end if;
    if p_sources is null or jsonb_typeof(p_sources) <> 'array' then
        raise exception 'Sources must be a JSON array' using errcode = '22023';
    end if;

    select s.id
      into v_session_id
      from public.chat_sessions s
     where s.id = p_session_id
       and s.user_id = v_user_id
     for update;
    if not found then
        raise exception 'Chat session not found' using errcode = 'P0002';
    end if;

    v_user_created_at := clock_timestamp();
    v_assistant_created_at := v_user_created_at + interval '1 microsecond';

    insert into public.chat_messages (session_id, role, content, sources, created_at)
    values (p_session_id, 'user', p_user_content, '[]'::jsonb, v_user_created_at)
    returning * into v_user_message;

    insert into public.chat_messages (session_id, role, content, sources, created_at)
    values (p_session_id, 'assistant', p_assistant_content, p_sources, v_assistant_created_at)
    returning * into v_assistant_message;

    return jsonb_build_object(
        'user_message_id', v_user_message.id,
        'assistant_message_id', v_assistant_message.id
    );
end;
$function$;

revoke all on function public.persist_chat_turn(uuid, text, text, jsonb)
    from public, anon, authenticated, service_role;
grant execute on function public.persist_chat_turn(uuid, text, text, jsonb) to authenticated;
