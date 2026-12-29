-- Run separately as the same project database owner each time.
-- Does not install extensions or require Cron for sharing to work.
do $setup$
declare
  job_id bigint;
begin
  if to_regprocedure('public.cleanup_doctor_shares()') is null then
    raise exception 'Apply the doctor sharing migration first';
  end if;
  if not exists (select 1 from pg_catalog.pg_available_extensions where name='pg_cron') then
    raise warning 'pg_cron is unavailable. No job scheduled. Use an external database scheduler.';
    return;
  end if;
  if not exists (select 1 from pg_catalog.pg_extension where extname='pg_cron') then
    raise warning 'Enable Supabase Cron (pg_cron), then rerun this script. No job scheduled.';
    return;
  end if;
  -- A named schedule updates the existing job for the current database user.
  select cron.schedule('chikitsa-share-cleanup', '*/5 * * * *',
                       'select public.cleanup_doctor_shares();') into job_id;
  if not exists (
    select 1 from cron.job where jobid=job_id and username=current_user
      and database=current_database() and active and schedule='*/5 * * * *'
      and command='select public.cleanup_doctor_shares();'
  ) then
    raise exception 'Could not verify the active doctor share cleanup schedule';
  end if;
  raise notice 'Verified cleanup job % every five minutes', job_id;
end
$setup$;
