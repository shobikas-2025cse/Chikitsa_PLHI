-- SECURITY INVOKER keeps existing RLS policies in force.
-- No table grants or RLS policies are changed.
-- Function EXECUTE permissions are restricted to authenticated users.

create or replace function public.confirm_prescription_document(
    p_document_id uuid
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $function$
declare
    v_document_type text;
    v_document_status text;
    v_extracted jsonb;
    v_extraction_status text;
    v_verification_status text;
    v_medications jsonb;
    v_medication jsonb;
    v_medication_count integer;
    v_count integer;
begin
    if auth.uid() is null then
        raise exception 'Authentication required' using errcode = '28000';
    end if;

    select d.document_type, d.extraction_status, d.extracted_data
      into v_document_type, v_document_status, v_extracted
      from public.medical_documents as d
      join public.health_profiles as hp on hp.id = d.profile_id
     where d.id = p_document_id
       and hp.user_id = auth.uid()
     for update of d;

    if not found then
        raise exception 'Document not found or not authorized' using errcode = 'P0002';
    end if;
    if v_document_type is distinct from 'prescription' then
        raise exception 'Document is not a prescription' using errcode = '22023';
    end if;
    if v_extracted->>'document_type' is distinct from 'prescription' then
    raise exception 'Stored extraction is not a prescription'
        using errcode = '22023';
end if;

    v_verification_status := v_extracted->>'verification_status';
    if v_document_status = 'confirmed'
       and v_verification_status = 'confirmed' then
        return pg_catalog.jsonb_build_object(
            'status', 'already_confirmed', 'items_inserted', 0
        );
    end if;
    if v_document_status is distinct from 'pending_confirmation'
       or v_verification_status is distinct from 'pending_user_confirmation' then
        raise exception 'Document is not awaiting confirmation' using errcode = '22023';
    end if;

    v_extraction_status := v_extracted->>'extraction_status';
    if v_extraction_status is distinct from 'completed'
       and v_extraction_status is distinct from 'needs_review' then
        raise exception 'Stored extraction is not ready for confirmation' using errcode = '22023';
    end if;

    v_medications := v_extracted #> '{extracted_fields,medications}';
    if pg_catalog.jsonb_typeof(v_medications) is distinct from 'array' then
        raise exception 'Medication extraction must be a JSON array' using errcode = '22023';
    end if;
    v_medication_count := pg_catalog.jsonb_array_length(v_medications);
    if v_medication_count < 1 or v_medication_count > 500 then
        raise exception 'Medication extraction must contain 1 to 500 items' using errcode = '22023';
    end if;

    for v_medication in
        select value from pg_catalog.jsonb_array_elements(v_medications) as medication(value)
    loop
        if pg_catalog.jsonb_typeof(v_medication) is distinct from 'object' then
            raise exception 'Stored medication extraction entries must be objects' using errcode = '22023';
        end if;
        if pg_catalog.jsonb_typeof(v_medication->'medicine_name') is distinct from 'string'
           or nullif(pg_catalog.btrim(v_medication->>'medicine_name'), '') is null
           or (v_medication ? 'dosage' and pg_catalog.jsonb_typeof(v_medication->'dosage') not in ('string', 'null'))
           or (v_medication ? 'frequency' and pg_catalog.jsonb_typeof(v_medication->'frequency') not in ('string', 'null'))
           or (v_medication ? 'duration' and pg_catalog.jsonb_typeof(v_medication->'duration') not in ('string', 'null'))
           or (v_medication ? 'instructions' and pg_catalog.jsonb_typeof(v_medication->'instructions') not in ('string', 'null'))
           or (v_medication ? 'evidence_text' and pg_catalog.jsonb_typeof(v_medication->'evidence_text') not in ('string', 'null'))
           or (v_medication ? 'review_reason' and pg_catalog.jsonb_typeof(v_medication->'review_reason') not in ('string', 'null'))
           or (v_medication ? 'needs_review' and pg_catalog.jsonb_typeof(v_medication->'needs_review') not in ('boolean', 'null'))
           or exists (
               select 1
                 from pg_catalog.jsonb_object_keys(v_medication) as entry(key)
                where entry.key not in (
                    'medicine_name', 'dosage', 'frequency', 'duration', 'instructions',
                    'evidence_text', 'needs_review', 'review_reason'
                )
           ) then
            raise exception 'Stored medication extraction is invalid' using errcode = '22023';
        end if;
    end loop;

    -- A pending document with existing rows indicates inconsistent prior state;
    -- fail closed rather than inserting duplicates.
    if exists (
        select 1 from public.prescription_items as pi
         where pi.document_id = p_document_id
    ) then
        raise exception 'Prescription items already exist for this pending document'
            using errcode = 'P0001';
    end if;

    insert into public.prescription_items (
        document_id, medicine_name, dosage, frequency, duration, instructions, verified
    )
    select
        p_document_id,
        value->>'medicine_name',
        value->>'dosage',
        value->>'frequency',
        value->>'duration',
        value->>'instructions',
        true
      from pg_catalog.jsonb_array_elements(v_medications) as medication(value);

    get diagnostics v_count = row_count;

    update public.medical_documents
       set extraction_status = 'confirmed',
           extracted_data = pg_catalog.jsonb_set(
               extracted_data, '{verification_status}', '"confirmed"'::jsonb, false
           )
     where id = p_document_id;

    return pg_catalog.jsonb_build_object(
        'status', 'confirmed', 'items_inserted', v_count
    );
end;
$function$;


create or replace function public.reject_prescription_document(
    p_document_id uuid
)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $function$
declare
    v_document_type text;
    v_document_status text;
    v_extracted jsonb;
    v_extraction_status text;
    v_verification_status text;
begin
    if auth.uid() is null then
        raise exception 'Authentication required' using errcode = '28000';
    end if;

    select d.document_type, d.extraction_status, d.extracted_data
      into v_document_type, v_document_status, v_extracted
      from public.medical_documents as d
      join public.health_profiles as hp on hp.id = d.profile_id
     where d.id = p_document_id
       and hp.user_id = auth.uid()
     for update of d;

    if not found then
        raise exception 'Document not found or not authorized' using errcode = 'P0002';
    end if;
    if v_document_type is distinct from 'prescription' then
        raise exception 'Document is not a prescription' using errcode = '22023';
    end if;
   if v_extracted->>'document_type' is distinct from 'prescription' then
    raise exception 'Stored extraction is not a prescription'
        using errcode = '22023';
end if;
    v_verification_status := v_extracted->>'verification_status';
    if v_document_status = 'confirmed' or v_verification_status = 'confirmed' then
        raise exception 'A confirmed document cannot be rejected' using errcode = '22023';
    end if;
    if v_verification_status = 'rejected' then
        return pg_catalog.jsonb_build_object('status', 'already_rejected');
    end if;
    if v_document_status is distinct from 'pending_confirmation'
       or v_verification_status is distinct from 'pending_user_confirmation' then
        raise exception 'Document is not awaiting confirmation' using errcode = '22023';
    end if;

    v_extraction_status := v_extracted->>'extraction_status';
    if v_extraction_status is distinct from 'completed'
       and v_extraction_status is distinct from 'needs_review' then
        raise exception 'Stored extraction is not awaiting review' using errcode = '22023';
    end if;
if exists (
    select 1
      from public.prescription_items as pi
     where pi.document_id = p_document_id
) then
    raise exception 'Prescription items already exist for this pending document'
        using errcode = 'P0001';
end if;
    update public.medical_documents
       set extracted_data = pg_catalog.jsonb_set(
           extracted_data, '{verification_status}', '"rejected"'::jsonb, false
       )
     where id = p_document_id;

    return pg_catalog.jsonb_build_object('status', 'rejected');
end;
$function$;
-- Only authenticated users may execute these RPCs.
revoke all on function public.confirm_prescription_document(uuid)
    from public, anon;

revoke all on function public.reject_prescription_document(uuid)
    from public, anon;

grant execute on function public.confirm_prescription_document(uuid)
    to authenticated;

grant execute on function public.reject_prescription_document(uuid)
    to authenticated;