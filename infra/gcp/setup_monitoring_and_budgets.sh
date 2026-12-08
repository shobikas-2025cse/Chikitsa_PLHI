#!/usr/bin/env bash
# Provision GCP Mumbai (asia-south1) Artifact Registry, Secret Manager shells,
# Cloud Billing budget alerts (50%, 80%, 100% of INR 5000), and Cloud Monitoring uptime alert.
# Fill in PROJECT_ID, BILLING_ACCOUNT_ID, and ALERT_EMAIL before running.

set -euo pipefail

PROJECT_ID="${1:?Usage: $0 <GCP_PROJECT_ID> <BILLING_ACCOUNT_ID> <ALERT_EMAIL>}"
BILLING_ACCOUNT_ID="${2:?Usage: $0 <GCP_PROJECT_ID> <BILLING_ACCOUNT_ID> <ALERT_EMAIL>}"
ALERT_EMAIL="${3:?Usage: $0 <GCP_PROJECT_ID> <BILLING_ACCOUNT_ID> <ALERT_EMAIL>}"
REGION="asia-south1"

gcloud config set project "${PROJECT_ID}"

gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  secretmanager.googleapis.com \
  cloudbuild.googleapis.com \
  monitoring.googleapis.com \
  billingbudgets.googleapis.com

gcloud artifacts repositories create chikitsa \
  --repository-format=docker \
  --location="${REGION}" \
  --description="Chikitsa backend images (Mumbai)" || true

for secret_name in \
  SUPABASE_URL \
  SUPABASE_ANON_KEY \
  SUPABASE_SERVICE_ROLE_KEY \
  SUPABASE_JWT_SECRET \
  GEMINI_API_KEY \
  SENTRY_DSN; do
  gcloud secrets create "${secret_name}" --replication-policy="user-managed" --locations="${REGION}" || true
done

echo "Create notification channel for ${ALERT_EMAIL} in Cloud Monitoring, then attach to uptime & budget alerts."
gcloud billing budgets create \
  --billing-account="${BILLING_ACCOUNT_ID}" \
  --display-name="Chikitsa Monthly Budget (INR 5000)" \
  --budget-amount="5000INR" \
  --threshold-rule=percent=0.5 \
  --threshold-rule=percent=0.8 \
  --threshold-rule=percent=1.0
