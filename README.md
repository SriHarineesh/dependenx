# DependenX

**Know what your change can break, before you merge.**

DependenX is a change impact analyzer for microservice repositories. Give it a change (two branches, a pasted diff, a GitHub pull request or an uploaded repository) and it:

1. detects what changed: files, lines, API endpoints and fields, function signatures, database tables and columns, config and events,
2. traces dependencies between services (HTTP calls, events, shared database tables, shared models, manifests, docker-compose),
3. finds **directly**, **indirectly** and **possibly** affected services, and keeps *confirmed* apart from *possible*,
4. explains **why**, with file and line evidence, in plain language (optional Gemini, rule-based fallback),
5. scores risk **0 to 100** (LOW 0 to 29, MEDIUM 30 to 59, HIGH 60 to 100),
6. recommends unit, integration and contract tests and suggested code changes,
7. draws the dependency graph coloured by risk, and keeps a history you can compare.

It is evidence-based and honest about limits: it says a service *may be affected* and shows the code that makes it so; when it finds no path it says "no impact detected", never "safe".

Built for VAYUTHON (19 to 20 Dec 2026).

---

## Quick start (laptop, no Docker)

You need **Python 3.10+** (tested on 3.11 and 3.13), **Node.js 20+** (tested on 22) and **git**.

### macOS / Linux

```bash
# 1. Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# 2. Frontend (the zip already includes a built UI in frontend/dist,
#    so you can skip this step unless you change the UI or have no dist folder)
cd ../frontend
npm install
npm run build

# 3. Run everything on one port
cd ../backend
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000**.

### Windows (PowerShell)

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cd ..\frontend            # optional: the zip includes a built UI
npm install
npm run build
cd ..\backend
uvicorn app.main:app --port 8000
```

Or run `bash start.sh` (macOS/Linux) / `start.bat` (Windows) from the project folder, which does the same steps.

### Development mode (hot reload)

```bash
# terminal 1
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8000
# terminal 2
cd frontend && npm run dev        # http://localhost:5173, proxies /api to :8000
```

### Docker (app + PostgreSQL)

```bash
docker compose up --build         # http://localhost:8000
```

The compose file runs one app container (UI + API) and PostgreSQL 16.

---

## Demo walkthrough (3 minutes)

The bundled project is **real code**: a trimmed copy of Google's open-source [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo) (Apache 2.0, commit `a90a1c8`). Eleven services in Go, C#, Node.js, Python and Java talk to each other over gRPC, plus a load generator. It is created automatically on first start. The four scenarios are *proposed* edits to that code, made to show what DependenX finds; they are not commits from Google's project. `docs/demo-script.md` has the spoken version.

1. Open **http://localhost:8000**, press **Get started**, then **02 Repository**. The default mode is **Upload changes**: drop a `.zip` or a `.diff`, or press one of the prepared diff buttons under the drop zone.
2. **Scenario 1: rename `Product.price_usd` to `price` in `protos/demo.proto`.** Result: **HIGH, 80/100**.
   - **Change workspace** shows the one-line proto diff: field number 5 is kept, so the wire format is unchanged, but code generated from the new proto loses `GetPriceUsd()`.
   - **Impact results**: Frontend is *directly affected, confirmed*: it calls `p.GetPriceUsd()` at `src/frontend/handlers.go:84` (and lines 171 and 290). Checkout Service is *confirmed*: `product.GetPriceUsd()` at `src/checkoutservice/main.go:355`. Recommendation Service also calls Product Catalog, but never reads the price, so its finding is *compatible*. Cart, Ads, Email, Payment and Shipping: *no detected impact*.
   - **Dependency graph**: 12 services and 30 evidence-backed dependency records (14 gRPC clients found in code, 16 service addresses from the Kubernetes manifests).
   - **AI recommendations**: add the new field under a new number and keep `price_usd` marked deprecated, update the two callers, and the contract and integration tests to run.
   - **Risk**: breaking API 30 + dependents 20 + criticality 15 + missing tests 15, each explained.
3. **Scenario 2: add `int32 discount_percent = 7` to `Product`.** **LOW, 2/100**: older clients ignore unknown fields.
4. **Scenario 3: remove the `CartService.EmptyCart` rpc.** **HIGH, 80/100**. Frontend calls it at `src/frontend/rpc.go:63` and Checkout Service at `src/checkoutservice/main.go:340`: both *confirmed*; the calls would fail with `UNIMPLEMENTED`.
5. **Bonus: rename `price_usd` with Frontend and Checkout updated in the same change.** **LOW, 10/100**: no caller of the old accessor is left.
6. **04 History**: every analysis with date, changed services and risk. Tick two rows and press **Compare** to see the risk delta and what each service got. PDF and JSON reports download from here and from each result.

The engine's own tests also keep a small made-up four-service Python project (`backend/samples/shoplite`) for OpenAPI, event, SQL and indirect-propagation cases; it is never shown on the site.

---

## Features

| Area | What works |
|---|---|
| Inputs | Branch comparison (git), pasted unified diff, GitHub PR or branches (public without token, private with a server-side token), ZIP upload (with or without `.git`), built-in sample scenarios |
| Change detection | Any language without a contract: renamed or removed struct, DTO and JSON fields and removed HTTP routes, from the changed lines (medium confidence); gRPC `.proto` contracts (renamed, removed, retyped or renumbered fields, removed or changed rpcs, removed messages, added fields), files with added and removed lines, Python function signatures, SQL tables and columns (CREATE/ALTER in migrations), OpenAPI 3 (YAML/JSON): removed/added endpoints, renamed/removed/added/retyped response fields, fields made optional, request changes; event schemas; shared Python models; handler return keys; published event keys; docker-compose config |
| Dependencies | Any language: URLs whose host is another service, service address variables (`CART_HOST`, `CATALOGUE_URL`), Spring Feign clients, docker-compose `depends_on`; gRPC clients and servers; Kubernetes `*_ADDR` service addresses; HTTP calls found in Python code and matched to OpenAPI operations, SQL queries in Python strings and `.sql` files matched to the table's owner (`database` edges), `@subscribe`/`publish_event` events, `dependenx.yaml` manifests, docker-compose env wiring, shared model imports. Each has a type, confidence and evidence |
| Impact | Changed / direct / indirect / potential / unaffected, plus a finding per service (confirmed / possible / compatible / none) and a per-service risk, with reasons, field-level propagation across hops, cycle protection |
| Risk | 0 to 100: breaking API change (30), affected dependents (20), schema incompatibility (20), critical service dependency (15), missing tests (15). LOW 0 to 29, MEDIUM 30 to 59, HIGH 60 to 100. Weights configurable. Not a probability |
| Output | Overview, change workspace, dependency graph, impact table, AI explanation and recommendations, risk, evidence; PDF and JSON export; history with side-by-side compare |
| UI | Landing (problem, solution, features, how it works, tech stack), dashboard (services, changes detected, affected services, high-risk changes, dependency overview, charts), repository upload, history, projects (create, upload, GitHub, delete), analysis workspace with live progress, results, dependency explorer (React Flow: zoom, pan, drag, select, detail panel, path highlight, filters, legend, minimap) |
| Storage | SQLite by default, PostgreSQL via `DEPENDENX_DATABASE_URL` |
| Security | Safe ZIP/TAR extraction (no absolute paths or `..`, only regular files written, size and file limits), uploaded `.git` sanitized (hooks removed, config replaced), git run with hooks and external tools disabled, nothing from a repo is executed, GitHub token stays on the server |

## Deploy (Railway, free plan)

The repo has a `Dockerfile` and `railway.json`, so Railway builds one service that serves the UI and the API on one link.

1. On railway.com: **New project → Deploy from GitHub repo → dependenx**.
2. In the same project: **New → Database → PostgreSQL**.
3. On the dependenx service, **Variables**: `DATABASE_URL` = `${{Postgres.DATABASE_URL}}`, and `GOOGLE_CLIENT_ID` = your OAuth client ID (optional, see below; the live client is in the Google Cloud project "dependenx"). Optional: `GEMINI_API_KEY`, `DEPENDENX_REQUIRE_LOGIN=true`.
4. **Settings → Networking → Generate domain**. Open `https://<your-app>.up.railway.app`.

Uploaded ZIP repos live on the container disk and are lost on redeploy; analyses, reports and users are in Postgres and stay.

## Google sign-in

The sign-in page is `/login`. The browser gets a Google ID token from Google Identity Services and posts it to `POST /api/auth/google`; the server checks it with Google (audience, issuer, expiry, verified email) and sets a signed HttpOnly cookie (`dx_session`, 7 days). No client secret is used and nothing secret reaches the browser. `GET /api/auth/me` returns the user, `POST /api/auth/logout` signs out. With `DEPENDENX_REQUIRE_LOGIN=true` every API route except health and sign-in needs a session.

The sign-in page links to `/privacy` and `/terms`, which Google asks for before an app is published. To turn it on, in Google Cloud console: create a project → **Google Auth Platform → Branding** (app name DependenX, your email) → **Audience**: External, then **Publish app** so any Google account can sign in → **Clients → Create client**: Web application, *Authorized JavaScript origins* `https://<your-app>.up.railway.app` and `http://localhost:8000`. Copy the client ID into `GOOGLE_CLIENT_ID`.

## Tests

```bash
cd backend && pytest                    # 62 tests
cd frontend && npm test                 # unit tests; the UI end-to-end tests run when the API is up:
VITE_API_URL=http://127.0.0.1:8000 npm test
```

## Environment variables

See `.env.example`. All optional:

| Variable | Default | Purpose |
|---|---|---|
| `DEPENDENX_DATABASE_URL` (or `DATABASE_URL`) | empty (SQLite) | e.g. `postgresql+psycopg://user:pass@localhost:5432/dependenx` |
| `DEPENDENX_DATA_DIR` | `backend/data` | uploads, snapshots, SQLite file |
| `DEPENDENX_GITHUB_TOKEN` (or `GITHUB_TOKEN`) | empty | private repos, higher rate limit; never sent to the browser |
| `DEPENDENX_GITHUB_API` | `https://api.github.com` | GitHub Enterprise |
| `DEPENDENX_MAX_UPLOAD_MB` / `_MAX_EXTRACT_MB` / `_MAX_EXTRACT_FILES` / `_MAX_DIFF_KB` | 50 / 200 / 20000 / 2048 | limits |
| `DEPENDENX_CORS_ORIGINS` | `http://localhost:5173,...` | allowed browser origins for dev |
| `DEPENDENX_SEED_SAMPLE` | `true` | create the bundled sample project on start |
| `DEPENDENX_SAMPLE` | `online-boutique` | which folder of `backend/samples/` to bundle (tests use `shoplite`) |
| `DEPENDENX_RISK_WEIGHTS` | empty | path to a JSON file overriding risk weights |
| `DEPENDENX_STATIC_DIR` | `frontend/dist` | built UI to serve |
| `DEPENDENX_GOOGLE_CLIENT_ID` (or `GOOGLE_CLIENT_ID`) | empty | turns on Google sign-in; the client ID is public, no secret needed |
| `DEPENDENX_REQUIRE_LOGIN` | `false` | `true` makes sign-in required for the app |
| `DEPENDENX_SECRET_KEY` (or `SECRET_KEY`) | generated | signs session cookies; empty = a random key kept in the database |
| `DEPENDENX_GEMINI_API_KEY` (or `GEMINI_API_KEY`) | empty | optional AI wording; server-side only. Empty = rule-based explanations |
| `DEPENDENX_FRONTEND_URL` (or `FRONTEND_URL`) | empty | added to the allowed CORS origins |
| `VITE_API_BASE_URL` (or `VITE_API_URL`) | empty | frontend only, when the UI is hosted apart from the API |

## Making your own repo analyzable

DependenX finds services as folders with an `openapi.yaml`/`openapi.json` or a `dependenx.yaml`. A manifest is optional but helps:

```yaml
# services/order_service/dependenx.yaml
name: Order Service
key: order-service
criticality: high          # critical | high | medium | low
owner: team-checkout
depends_on: [user-service, inventory-service]
```

Python services are read with the AST. Every other language (Go, Java, Kotlin, C#, JavaScript, TypeScript, Ruby, PHP, Rust, Elixir, C, C++, Scala, Swift and more) is read as text: service URLs and address variables, gRPC clients and servers, routes and field names. Services are found from manifests, OpenAPI files, docker-compose build folders and any folder with its own Dockerfile or package file (`pom.xml`, `package.json`, `go.mod`, `Cargo.toml`, `*.csproj`, `Gemfile`, `composer.json`, `mix.exs` ...). A repository that is one application becomes one service. Every report lists the languages it read and the files it could not read. See `docs/KNOWN_LIMITATIONS.md`.

## Project layout

```
backend/   FastAPI app, analysis engine, tests, Online Boutique sample (real code) and the ShopLite test project
frontend/  React + TypeScript + Vite + Tailwind + React Flow + Recharts
docs/      ARCHITECTURE, problem-statement, demo-script, IMPLEMENTATION_PLAN, KNOWN_LIMITATIONS
Dockerfile, docker-compose.yml, .env.example, start.sh, start.bat
```

## API

`GET /api/health` · `GET /api/dashboard` · `POST/GET /api/projects` · `GET/DELETE /api/projects/{id}` · `POST /api/projects/{id}/upload` · `POST /api/projects/{id}/rescan` · `POST /api/projects/{id}/analyze` · `GET /api/analyses/{id}` · `GET /api/analyses/{id}/report[?format=pdf|json]` · `GET /api/analyses/{id}/graph` · `GET /api/samples` · `GET /api/samples/diff?branch=` · `GET /api/github/status`.

Sign-in: `GET /api/auth/config` · `POST /api/auth/google` · `GET /api/auth/me` · `POST /api/auth/logout`.

Blueprint endpoints: `POST /api/repositories/upload` (ZIP or diff) · `POST /api/analysis/start` · `GET /api/analysis/{id}` · `GET /api/dependencies/{id}` · `GET /api/impact/{id}` · `GET /api/reports/{id}` · `GET /api/history` · `GET /api/history/compare?a=&b=`. Interactive docs at `/docs`.

## Recorded demo

The static demo (`npm run build:demo`, the single HTML file) replays real engine output from `frontend/src/demo/recorded.json`. After an engine change, regenerate it with `cd backend && python scripts/record_demo.py`.
