-- Safe, idempotent backfill to upgrade existing medical_documents.display_name rows
-- to the "Patient Name – Provider Name – Document Type" format when metadata exists.
-- Never modifies file_name, storage_path, verified health_records, or manually edited names.

with computed as (
    select
        d.id,
        nullif(btrim(d.file_name), '') as orig_file,
        nullif(btrim(d.display_name), '') as current_display,
        nullif(btrim(d.extracted_data->>'display_name'), '') as extracted_legacy_display,
        coalesce(d.extracted_data->>'display_name_edited', 'false') = 'true' as is_edited,
        (
            d.extracted_data is not null
            and (
                nullif(btrim(d.extracted_data->>'patient_name'), '') is not null
                or nullif(btrim(d.extracted_data->>'provider_name'), '') is not null
                or nullif(btrim(d.extracted_data->>'report_category'), '') is not null
                or (
                    jsonb_typeof(d.extracted_data->'extracted_fields'->'lab_results') = 'array'
                    and jsonb_array_length(d.extracted_data->'extracted_fields'->'lab_results') > 0
                )
                or (
                    jsonb_typeof(d.extracted_data->'extracted_fields'->'medications') = 'array'
                    and jsonb_array_length(d.extracted_data->'extracted_fields'->'medications') > 0
                )
            )
        ) as has_extracted_content,
        coalesce(
            nullif(btrim(d.extracted_data->>'patient_name'), ''),
            nullif(btrim(p.full_name), '')
        ) as patient_label,
        nullif(btrim(d.extracted_data->>'provider_name'), '') as provider_label,
        case
            when lower(coalesce(nullif(btrim(d.extracted_data->>'report_category'), ''), ''))
                 in ('prescription form', 'prescription', 'medical prescription', 'medical prescription form', 'doctor prescription', 'rx', 'rx form')
                then 'Prescription'
            when lower(coalesce(nullif(btrim(d.extracted_data->>'report_category'), ''), ''))
                 in ('lab report', 'laboratory report', 'lab test report', 'pathology report', 'diagnostic report')
                then 'Lab Report'
            when nullif(btrim(d.extracted_data->>'report_category'), '') is not null
                then btrim(d.extracted_data->>'report_category')
            when lower(coalesce(d.document_type, '')) = 'prescription'
                then 'Prescription'
            when lower(coalesce(d.document_type, '')) in ('lab', 'lab_report')
                then 'Lab Report'
            else null
        end as category_label,
        case
            when nullif(btrim(d.extracted_data->>'provider_name'), '') is not null
                 and nullif(btrim(d.extracted_data->>'report_category'), '') is not null
                 and lower(btrim(d.extracted_data->>'provider_name'))
                     <> lower(btrim(d.extracted_data->>'report_category'))
                then btrim(d.extracted_data->>'provider_name') || ' – ' || btrim(d.extracted_data->>'report_category')
            else coalesce(
                nullif(btrim(d.extracted_data->>'provider_name'), ''),
                nullif(btrim(d.extracted_data->>'report_category'), '')
            )
        end as legacy_two_part
    from public.medical_documents d
    left join public.health_profiles p
      on p.id = d.profile_id
),
formatted as (
    select
        id,
        orig_file,
        current_display,
        is_edited,
        has_extracted_content,
        legacy_two_part,
        extracted_legacy_display,
        case
            when not has_extracted_content
                 or (
                     patient_label is null
                     and provider_label is null
                     and legacy_two_part is null
                 )
                then coalesce(orig_file, 'Medical Document')
            else left(
                array_to_string(
                    array_remove(
                        array[
                            patient_label,
                            case
                                when provider_label is not null
                                     and lower(provider_label) <> lower(coalesce(patient_label, ''))
                                    then provider_label
                                else null
                            end,
                            case
                                when category_label is not null
                                     and lower(category_label) <> lower(coalesce(patient_label, ''))
                                     and lower(category_label) <> lower(coalesce(provider_label, ''))
                                    then category_label
                                else null
                            end
                        ],
                        null
                    ),
                    ' – '
                ),
                200
            )
        end as next_display_name
    from computed
)
update public.medical_documents as d
   set display_name = f.next_display_name,
       extracted_data = case
           when d.extracted_data is not null
               then jsonb_set(d.extracted_data, '{display_name}', to_jsonb(f.next_display_name), true)
           else d.extracted_data
       end
  from formatted as f
 where d.id = f.id
   and not f.is_edited
   and f.has_extracted_content
   and f.next_display_name is not null
   and (
       f.current_display is null
       or lower(f.current_display) = lower(coalesce(f.orig_file, ''))
       or (f.legacy_two_part is not null and lower(f.current_display) = lower(f.legacy_two_part))
       or (f.extracted_legacy_display is not null and lower(f.current_display) = lower(f.extracted_legacy_display))
   )
   and (
       f.next_display_name is distinct from f.current_display
       or f.next_display_name is distinct from f.extracted_legacy_display
   );
