-- Safe, idempotent migration to add human-readable display_name on medical_documents
-- while preserving original file_name and UUID-based storage_path.
-- Review and apply manually to the target Supabase project.

alter table public.medical_documents
    add column if not exists display_name text;

-- Backfill existing records non-destructively when display_name is null.
-- Never overwrites file_name or storage_path, and never fabricates missing provider/category.
update public.medical_documents
   set display_name = coalesce(
       nullif(btrim(extracted_data->>'display_name'), ''),
       case
           when nullif(btrim(extracted_data->>'provider_name'), '') is not null
                and nullif(btrim(extracted_data->>'report_category'), '') is not null
                and lower(btrim(extracted_data->>'provider_name'))
                    <> lower(btrim(extracted_data->>'report_category'))
               then btrim(extracted_data->>'provider_name') || ' – ' || btrim(extracted_data->>'report_category')
           else coalesce(
               nullif(btrim(extracted_data->>'provider_name'), ''),
               nullif(btrim(extracted_data->>'report_category'), '')
           )
       end,
       nullif(btrim(file_name), ''),
       'Medical Document'
   )
 where display_name is null;
