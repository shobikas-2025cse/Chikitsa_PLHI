-- Safe, idempotent migration for Family Health Profiles and longitudinal query indexes.
-- Review and apply manually in the Supabase SQL Editor for the target project.
-- Preserves all existing health_profiles, medical_documents, health_records, and RLS policies.

-- 1. Extend public.health_profiles with clinical family profile fields.
--    Age is NEVER stored independently; it is dynamically calculated from date_of_birth.
alter table public.health_profiles
    add column if not exists relationship text not null default 'self',
    add column if not exists date_of_birth date,
    add column if not exists sex_category text,
    add column if not exists pregnancy_status text,
    add column if not exists photo_url text,
    add column if not exists clinical_notes text,
    add column if not exists is_archived boolean not null default false,
    add column if not exists updated_at timestamptz not null default now();

do $$
begin
    if not exists (
        select 1
          from pg_constraint
         where conname = 'health_profiles_sex_category_check'
           and conrelid = 'public.health_profiles'::regclass
    ) then
        alter table public.health_profiles
            add constraint health_profiles_sex_category_check
            check (
                sex_category is null
                or sex_category in ('female', 'male', 'intersex', 'unspecified')
            );
    end if;

    if not exists (
        select 1
          from pg_constraint
         where conname = 'health_profiles_pregnancy_status_check'
           and conrelid = 'public.health_profiles'::regclass
    ) then
        alter table public.health_profiles
            add constraint health_profiles_pregnancy_status_check
            check (
                pregnancy_status is null
                or pregnancy_status in (
                    'not_pregnant',
                    'pregnant_trimester_1',
                    'pregnant_trimester_2',
                    'pregnant_trimester_3',
                    'postpartum',
                    'unknown'
                )
            );
    end if;

    if not exists (
        select 1
          from pg_constraint
         where conname = 'health_profiles_dob_not_future_check'
           and conrelid = 'public.health_profiles'::regclass
    ) then
        alter table public.health_profiles
            add constraint health_profiles_dob_not_future_check
            check (date_of_birth is null or date_of_birth <= current_date);
    end if;
end $$;

-- 2. Maintain updated_at cleanly on profile updates.
create or replace function public.touch_health_profile_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $function$
begin
    new.updated_at := now();
    return new;
end;
$function$;

drop trigger if exists health_profiles_touch_updated_at on public.health_profiles;
create trigger health_profiles_touch_updated_at
    before update on public.health_profiles
    for each row
    execute function public.touch_health_profile_updated_at();

-- 3. Indexes for family profile isolation, chronological comparison, and parameter queries.
create index if not exists health_profiles_user_archived_idx
    on public.health_profiles (user_id, is_archived, created_at asc);

create index if not exists medical_documents_profile_report_date_idx
    on public.medical_documents (profile_id, report_date);

create index if not exists health_records_doc_verified_test_idx
    on public.health_records (document_id, verified, test_name);

-- 4. Ensure authenticated users have UPDATE on public.health_profiles while RLS enforces ownership.
grant select, insert, update on public.health_profiles to authenticated;
