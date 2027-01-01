# Casebench V5 · Hosted deployment

V5 supports a free-tier hosted demo and invitation-only private report workspaces. In hosted mode the server executes only bundled reference and baseline samples. Uploaded code never reaches the Docker runner, even if the Docker flag is set. Local Evaluate.cmd still supports one to six editable candidates and practice tracking.

## Architecture

- Single FastAPI process on Render Free, Singapore region, serving the existing frontend.
- Neon PostgreSQL (separate from the local SQLite file) stores accounts, sessions, reports and reviews.
- Public guests can compare built-in solutions, export their result and browse the library without database writes. Reports are not saved for guests.
- Private accounts are invitation-only. Each user's records are isolated by account ID. Passwords are salted and scrypt-hashed; session tokens are hashed at rest, expire in seven days and use an HTTPS-only, HttpOnly, SameSite Strict cookie.
- Same-origin JSON mutations, bounded request bodies, basic process-wide rate limiting, restricted hostnames, a Content Security Policy and /healthz are included. These are small personal demo safeguards, not a production security audit or distributed rate limiter.

## Deploy on a free Render web service

1. Create an empty PostgreSQL project in Neon on the free plan. Use the connection string with TLS enabled. Keep credentials private.
2. Grant Render access to the private HPD-007/casebench GitHub repository. Use the checked-in render.yaml Blueprint or create a free Python web service manually from main.
3. Build command: `python -m pip install -r requirements.txt`.
4. Start command: `python -m uvicorn app:app --host 0.0.0.0 --port $PORT`.
5. Health check: `/healthz`. Use free instance type. Set CASEBENCH_CLOUD=1 and CASEBENCH_DOCKER=0. Render supplies RENDER_EXTERNAL_HOSTNAME automatically.
6. Set CASEBENCH_DATABASE_URL in the service's private environment settings. Set CASEBENCH_INVITE to a random secret of at least 24 characters (Blueprint generates one). Do not commit either secret. If no DB is configured the app deliberately starts as guest-only.
7. Visit the HTTPS service URL. Click Sign in, then Create account. Enter your own username, a unique password of at least 12 characters and the invitation code. Once you have an account, remove or rotate CASEBENCH_INVITE to stop further registration. Existing accounts can still sign in.
8. Smoke-test a guest run, a private run and a saved review. Sign out and ensure private data is unavailable.

## Operating constraints

No paid instances, storage or APIs are required for this stage. Free instances may sleep, have quotas and be subject to provider changes. No guarantee of availability or free quota. A free Render filesystem is ephemeral, so persistent hosted account data requires PostgreSQL. Local progress and hosted progress are distinct; no automatic transfer of local history or existing passwords. The browser lab runs in isolated workers and exports results locally. See README for optional AI configuration. Standard examples award no practice credit. Browser C attempts are self-reported. No password reset or email delivery is enabled in V5; keep your password in a password manager.

Do not enable cloud Docker access or expose local Evaluate.cmd directly. Runtime is one process, and rate limiting is process-local. Before making a production service with public registrations, add distributed rate limiting, managed identity/recovery, monitoring and an independent security review.

## CI

The Windows launcher and local evaluator are regression tested. The Linux CI job exercises PostgreSQL, Docker and the real hosted HTTPS browser flow, including guest isolation, account registration, saved review, logout and login. Synthetic test credentials are used only against ephemeral CI databases.
