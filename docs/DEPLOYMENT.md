# Render and Vercel deployment checklist

Use staging first. The development Compose stack runs reloaders and Vite. Keep it local. A release requires a separate decision by the team.

## API on Render

1. Configure a Docker web service using the repository, `backend` as the build context and its Dockerfile. Preserve the image's `/app` working directory. Use its default port 8000 with a matching service port or set the start command below when the host supplies PORT.
2. Configure the backend settings from the [README](../README.md#configuration) in the service secret settings. Use `APP_ENVIRONMENT=production` and explicit HTTPS frontend origins without paths. Keep Supabase and Gemini credentials out of image layers. Enable sharing only after verifying the matching project's privileged key, database functions, cleanup schedule and access policies.
3. Set the health path to `/api/v1/health`. Use one Uvicorn worker per instance and size memory for CPU OCR. Provide writable persistent storage for `/home/chikitsa/.paddlex` where available, with access for UID 10001. Otherwise plan for cold downloads after replacement.
4. Verify model readiness and run synthetic staging checks. Configure trusted proxy handling for HTTPS and client addresses, rate limits and log redaction as described in the [Stage 9 guide](STAGE_9_DOCTOR_SHARING.md).

```sh
exec python -m uvicorn backend.main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

## UI on Vercel

Use `frontend` as project root, Node 22, `npm ci`, `npm run build` and output directory `dist`. Preserve `vercel.json` for direct SPA routes. Set the four public Vite values at build time. Use the HTTPS API address including `/api/v1` and the canonical HTTPS UI origin for doctor links. Rebuild after changes.

Verify authorized Supabase Auth redirect URLs, storage policies and schema prerequisites with the project owner. Test sign-in, a synthetic report, review, comparison, copilot, direct `/doctor-share` navigation, QR access and revocation. Validate CORS from the canonical UI. Keep staging and production settings separate. Record the last working versions of both services before release.
