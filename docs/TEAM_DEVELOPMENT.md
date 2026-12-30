# Team development

Each contributor should use a separate clone, local env files and a distinct development account. Ask the project owner for the public project settings and only the development secrets needed for your work. Use an approved private channel. Keep patient files, QR links, dumps, screenshots of real records and credentials out of Git and issue reports.

## First run

Follow the [README quick start](../README.md). One project owner verifies the existing database and storage policies. Teammates sharing that project do not rerun migrations. Use synthetic profiles and reports so tests do not interfere with each other.

## One branch per change

Start with a clean working tree. Follow these steps for a new change after setup has merged. Substitute a descriptive branch name.

```powershell
git status --short
git fetch origin
git switch main
git pull --ff-only
git switch -c feature/report-filters
docker compose up -d --build
```

Edit source on the host. Run the [test commands](../README.md#verify-changes) and check `git diff --check`. Review staged changes with `git diff --cached` before committing. Include lockfile changes when npm dependencies change. Push your own feature branch and open a pull request to main. Describe the change, synthetic checks, migration implications and any new configuration. Ask another teammate to review and wait for CI before merging.

## CI scope

Pull requests targeting main and pushes to main or `feature/**` run Python tests, Node tests, type checking, a production build, lint, disposable PostgreSQL sharing checks and Docker verification. Docker uses example env files and needs access to public package and model hosts. It tests OCR separately from API health. No production secrets, automatic deployments or merges are required.

The pytest suite includes mocked API integration and live-harness helper tests. Scripts in `backend/integration_tests` can write to hosted services. Keep them outside regular CI and use them only with explicit approval on a disposable project. See [doctor sharing](STAGE_9_DOCTOR_SHARING.md) for the mocked Chrome test and local instructions.
