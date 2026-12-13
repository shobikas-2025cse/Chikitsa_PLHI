-- PROPOSAL ONLY: review and apply manually after validating deployed schema/RLS.
-- Atomically confirms one owned medical document and inserts its health records.
create or replace function public.confirm_medical_document(
    p_document_id uuid,
    p_records jsonb
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $function$
declare
    v_user_id uuid;
    v_status text;
    v_extracted jsonb;
    v_record jsonb;
    v_count integer := 0;
    v_value numeric;
    v_min numeric;
    v_max numeric;
begin
    v_user_id := auth.uid();
    if v_user_id is null then
        raise exception 'Authentication required' using errcode = '28000';
    end if;
    if p_records is null or pg_catalog.jsonb_typeof(p_records) <> 'array'
       or pg_catalog.jsonb_array_length(p_records) = 0
       or pg_catalog.jsonb_array_length(p_records) > 500 then
        raise exception 'Records must be a JSON array containing 1 to 500 items' using errcode = '22023';
    end if;

    -- Lock serializes confirmations for this document. A concurrent invocation
    -- waits, then observes the committed confirmed status and inserts nothing.
    select d.extraction_status, d.extracted_data
      into v_status, v_extracted
      from public.medical_documents as d
      join public.health_profiles as hp on hp.id = d.profile_id
     where d.id = p_document_id
       and hp.user_id = v_user_id
     for update of d;
    if not found then
        raise exception 'Document not found or not authorized' using errcode = 'P0002';
    end if;
    if v_status = 'confirmed' then
        raise exception 'Document already confirmed' using errcode = 'P0001';
    end if;
    if v_status is distinct from 'pending_confirmation'
       or v_extracted->>'verification_status' is distinct from 'pending_user_confirmation'
       or v_extracted->>'extraction_status' is null
       or v_extracted->>'extraction_status' not in ('completed', 'needs_review') then
        raise exception 'Document is not ready for confirmation' using errcode = '22023';
    end if;

    -- Validate every record before issuing any insert.
    for v_record in select value from pg_catalog.jsonb_array_elements(p_records)
    loop
        if pg_catalog.jsonb_typeof(v_record) <> 'object'
           or not (v_record ? 'test_name')
           or pg_catalog.jsonb_typeof(v_record->'test_name') <> 'string'
           or nullif(pg_catalog.btrim(v_record->>'test_name'), '') is null
           or v_record ? 'verified'
           or exists (
               select 1 from pg_catalog.jsonb_object_keys(v_record) as k(key)
               where k.key not in ('test_name', 'value', 'unit', 'reference_min', 'reference_max', 'status')
           ) then
            raise exception 'Record has invalid or unsupported fields' using errcode = '22023';
        end if;
        if (v_record ? 'value' and pg_catalog.jsonb_typeof(v_record->'value') not in ('number', 'null'))
           or (v_record ? 'reference_min' and pg_catalog.jsonb_typeof(v_record->'reference_min') not in ('number', 'null'))
           or (v_record ? 'reference_max' and pg_catalog.jsonb_typeof(v_record->'reference_max') not in ('number', 'null')) then
            raise exception 'Numeric fields must be JSON numbers or null' using errcode = '22023';
        end if;
        if (v_record ? 'unit' and pg_catalog.jsonb_typeof(v_record->'unit') not in ('string', 'null'))
           or (v_record ? 'status' and pg_catalog.jsonb_typeof(v_record->'status') not in ('string', 'null')) then
            raise exception 'unit and status must be strings or null' using errcode = '22023';
        end if;
        v_value := (v_record->>'value')::numeric;
        v_min := (v_record->>'reference_min')::numeric;
        v_max := (v_record->>'reference_max')::numeric;
    end loop;

    for v_record in select value from pg_catalog.jsonb_array_elements(p_records)
    loop
        v_value := (v_record->>'value')::numeric;
        v_min := (v_record->>'reference_min')::numeric;
        v_max := (v_record->>'reference_max')::numeric;
        insert into public.health_records (
            document_id, test_name, value, unit, reference_min, reference_max, status, verified
        ) values (
            p_document_id, pg_catalog.btrim(v_record->>'test_name'), v_value,
            v_record->>'unit', v_min, v_max, v_record->>'status', true
        );
        v_count := v_count + 1;
    end loop;

    update public.medical_documents
       set extraction_status = 'confirmed',
           extracted_data = pg_catalog.jsonb_set(
               extracted_data, '{verification_status}', '"confirmed"'::jsonb, false
           )
     where id = p_document_id;
    return pg_catalog.jsonb_build_object('status', 'confirmed', 'records_inserted', v_count);
end;
$function$;

revoke all on function public.confirm_medical_document(uuid, jsonb) from public, anon, service_role;
grant execute on function public.confirm_medical_document(uuid, jsonb) to authenticated;
