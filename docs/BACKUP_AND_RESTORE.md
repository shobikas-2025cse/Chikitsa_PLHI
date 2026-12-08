# Backup & Restore Procedure (Supabase Mumbai `ap-south-1`)

## 1. Automated Backups & PITR
- **Production:** Use Supabase **Pro** plan in `ap-south-1` (Mumbai) with automated daily backups and Point-in-Time Recovery (PITR) enabled (if enabled on the project add-on).
- **Storage (`health-documents` bucket):** Maintain encrypted periodic snapshot sync to a Mumbai-region GCS bucket (`gs://chikitsa-prod-storage-backup-asia-south1`) with Uniform Bucket-Level Access and 30-day lifecycle retention.

## 2. Logical Backup Command (Pre-Migration Safety Snapshot)
```bash
pg_dump --format=custom --no-owner --no-privileges \
  --schema=public "$STAGING_DATABASE_URL" > chikitsa_staging_$(date +%F).dump
```

## 3. Staging Restore Verification Procedure (Must Be Executed Before Production Launch)
1. Provision or target a clean staging database (`STAGING_RESTORE_TEST_URL`).
2. Restore the dump or trigger a Supabase PITR restore to a staging branch/project:
   ```bash
   pg_restore --clean --if-exists --no-owner --no-privileges \
     --dbname="$STAGING_RESTORE_TEST_URL" chikitsa_staging_YYYY-MM-DD.dump
   ```
3. Run the RLS verification test (`database/tests/rls_verification.sql`) against the restored database to confirm Row Level Security and triggers are intact.
4. Confirm row counts across `profiles`, `documents`, `extractions`, `timeline_events`, and `consent_records` match the pre-backup snapshot.

> **Verification Status:** Not yet executed on a live Supabase project (no staging Supabase project URL/credentials configured in this workspace).
