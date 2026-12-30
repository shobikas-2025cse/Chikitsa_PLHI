# Docker development

Follow the [PowerShell quick start](../README.md) to create both environment files safely. Use Linux containers on Docker Desktop. A practical starting budget for x86-64 is four CPU cores, 6-8 GB of Docker memory and 10 GB of free disk. Allow tens of minutes for a cold build on broadband, longer on a slow connection. First model download can take several minutes. Subsequent starts still load weights into memory.

## What runs

The backend build context is `backend/`. Copying its files into `/app/backend` and starting Uvicorn from `/app` preserves package imports. Python 3.11 uses Debian's GL, GLib and OpenMP runtime libraries (`libgl1`, `libglib2.0-0`, `libgomp1`) for OpenCV and CPU inference. The image starts one server. Compose adds reload, file polling and an init process for signal forwarding.

The frontend context is `frontend/`. Node 22 runs `npm ci` before copying source. Only source, HTML and Vite config are mounted, leaving Linux dependencies in the image. Vite polls for Windows edits. Both Docker ignore files allow only build inputs. Update them when adding new source formats or directories. The repository root is outside both contexts.

## Startup and model cache

1. Check `docker version` and `docker compose version`. If the Linux engine pipe is missing, start Docker Desktop and wait until the engine is ready.
2. Run `docker compose config --quiet`. Avoid printing expanded configuration because it includes environment values.
3. Run `docker compose up --build`. Compose starts Vite after the HTTP health check passes. Check `docker compose logs -f backend` for separate OCR readiness.
4. Open http://localhost:5173 and http://localhost:8000/docs. Use `Invoke-RestMethod http://localhost:8000/api/v1/health` for a PowerShell check.

A single locked subprocess loads `PP-OCRv6_small_det` and `PP-OCRv6_tiny_rec`. PaddleX uses `PADDLE_PDX_CACHE_HOME/official_models`. The named `ocr_models` volume mounts at `/home/chikitsa/.paddlex` for the non-root runtime user. Outside Docker the default cache is under the user's home directory. Reload restarts the worker and reuses cached files. Warmup has a four-minute timeout. A failed warmup logs an error and the next OCR request retries. HTTP health alone does not test models or credentials.

```powershell
docker compose exec backend ls -l /home/chikitsa/.paddlex/official_models
docker compose down
docker compose run --rm --no-deps backend python -m backend.tests.smoke_ocr
docker compose up -d
```

The standalone smoke check generates a glucose result in memory. Run with the API stopped to avoid loading an extra model copy. Ordinary `down` keeps the cache. Removing volumes forces a new download.

## Development and troubleshooting

- **Changes missing** - Check Docker Desktop file access. Edit files under `frontend/src` or `backend/routes` and watch service logs. Mounted sources are read-only inside the containers. Rebuild after changing manifests, adding top-level backend files or editing unmounted files. Update Compose mounts for new top-level modules.
- **New packages** - Update the relevant manifest and lockfile, then run `docker compose up -d --build`. To retry a stalled package download, rerun the build. BuildKit caches downloaded dependencies.
- **Environment changed** - Use `docker compose up -d --force-recreate`. Restart alone reuses old settings.
- **Ports busy** - Run `Get-NetTCPConnection -LocalPort 5173,8000 -State Listen` and identify the owner before closing any existing server.
- **Login or CORS issues** - Check that both sets of public Supabase settings reference the same development project. Match the exact frontend protocol, host and port. Use the host address in Vite, never `http://backend:8000` in a browser.
- **OCR unavailable** - Check Docker memory and disk, outbound access to PaddleX model hosts and write permissions on the cache. Run the standalone check above. Container startup needs no GPU.

## Phone and QR tests

Use synthetic data on trusted Wi-Fi. Set `$env:BIND_IP='0.0.0.0'` in the Compose PowerShell session to opt into LAN access. Limit the firewall to the private test network. For a PC at 192.168.1.20 use `http://192.168.1.20:5173` for both the frontend public URL and backend allowed origin, and `http://192.168.1.20:8000/api/v1` for the API URL. Recreate services and open that frontend address on both devices. Follow [the sharing checks](STAGE_9_DOCTOR_SHARING.md). Restore localhost settings, run `Remove-Item Env:BIND_IP` and recreate services when finished.
