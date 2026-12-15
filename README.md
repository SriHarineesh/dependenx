# DependenX

**Know what your change can break, before you merge.**

DependenX is a change impact analyzer for microservice repositories. Give it a change (two branches, a pasted diff, a GitHub pull request or an uploaded repository) and it:

1. detects what changed in contracts and code,
2. traces dependencies between services (HTTP calls, events, shared models, manifests, docker-compose),
3. finds **directly** and **indirectly** affected services,
4. explains **why**, with file and line evidence,
5. scores risk **0 to 100** (Low / Medium / High),
6. recommends the tests to run,
7. draws the dependency graph with the impact path highlighted.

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

The ShopLite sample (5 FastAPI services: User, Order, Payment, Notification, Inventory) is created automatically on first start.

1. Open **http://localhost:8000** and press **Run the live demo**, or go to **Analyze → Demo scenarios**.
2. Pick **Rename user_id to id in User Service** → **Analyze impact**. Watch the 7 steps run.
3. The result: **HIGH, 74/100**.
   - **User Service** changed (`openapi.yaml` and `app/main.py`).
   - **Order Service: directly affected.** It reads `user["user_id"]` at `services/order_service/app/main.py:21`.
   - **Payment Service: indirectly affected.** It reads `order["user_id"]` from Order's response (`services/payment_service/app/main.py:19`), and Order copies that value from User.
   - **Notification Service: no impact detected.** It calls User but only reads `email` and `name`.
   - **Inventory Service: no impact detected.** No path from User.
4. Open the **Graph** tab: click Order Service for its evidence, click the path chip `C1: User → Order → Payment` to highlight it, toggle the state filters.
5. **Risk** tab shows where each point came from. **Tests** lists contract and integration tests. Download the **PDF** or **JSON** report.
6. Go back and run **Add optional phone field to User**: **LOW, 2/100**, no consumer affected.
7. Optional extras: **Rename amount to amount_paid in payment.completed** (event change, Notification direct, MEDIUM 58) and **Rename user_id to id, Order Service updated in the same change** (LOW 16: the fix removes the impact).
8. **Paste a diff** mode: press *load rename-user-id* to fill the box with the real diff, then **ANALYZE IMPACT**.

---

## Features

| Area | What works |
|---|---|
| Inputs | Branch comparison (git), pasted unified diff, GitHub PR or branches (public without token, private with a server-side token), ZIP upload (with or without `.git`), built-in sample scenarios |
| Contract diff | OpenAPI 3 (YAML/JSON): removed/added endpoints, renamed/removed/added/retyped response fields, fields made optional, request changes; event schemas; shared Python models; handler return keys; published event keys; docker-compose config |
| Dependencies | HTTP calls found in Python code and matched to OpenAPI operations, `@subscribe`/`publish_event` events, `dependenx.yaml` manifests, docker-compose env wiring, shared model imports. Each has a type, confidence and evidence |
| Impact | Changed / direct / indirect / potential / unaffected, with per-service reasons, field-level propagation across hops, cycle protection |
| Risk | 0 to 100 weighted score, explained factor by factor. LOW 0 to 34, MEDIUM 35 to 69, HIGH 70 to 100. Weights configurable. Not a probability |
| Output | Overview, changed files, breaking changes, affected services, dependency paths, risk, recommended tests, evidence; PDF and JSON export |
| UI | Landing, dashboard (real DB stats + charts), projects (create, upload, GitHub, delete), analysis workspace with live progress, results, dependency explorer (React Flow: zoom, pan, drag, select, detail panel, path highlight, filters, legend, minimap) |
| Storage | SQLite by default, PostgreSQL via `DEPENDENX_DATABASE_URL` |
| Security | Safe ZIP/TAR extraction (no absolute paths or `..`, only regular files written, size and file limits), uploaded `.git` sanitized (hooks removed, config replaced), git run with hooks and external tools disabled, nothing from a repo is executed, GitHub token stays on the server |

## Tests

```bash
cd backend && pytest                    # 35 tests
cd frontend && npm test                 # unit tests; the UI end-to-end tests run when the API is up:
VITE_API_URL=http://127.0.0.1:8000 npm test
```

## Environment variables

See `.env.example`. All optional:

| Variable | Default | Purpose |
|---|---|---|
| `DEPENDENX_DATABASE_URL` | empty (SQLite) | e.g. `postgresql+psycopg://user:pass@localhost:5432/dependenx` |
| `DEPENDENX_DATA_DIR` | `backend/data` | uploads, snapshots, SQLite file |
| `DEPENDENX_GITHUB_TOKEN` (or `GITHUB_TOKEN`) | empty | private repos, higher rate limit; never sent to the browser |
| `DEPENDENX_GITHUB_API` | `https://api.github.com` | GitHub Enterprise |
| `DEPENDENX_MAX_UPLOAD_MB` / `_MAX_EXTRACT_MB` / `_MAX_EXTRACT_FILES` / `_MAX_DIFF_KB` | 50 / 200 / 20000 / 2048 | limits |
| `DEPENDENX_CORS_ORIGINS` | `http://localhost:5173,...` | allowed browser origins for dev |
| `DEPENDENX_SEED_SAMPLE` | `true` | create the ShopLite sample on start |
| `DEPENDENX_RISK_WEIGHTS` | empty | path to a JSON file overriding risk weights |
| `DEPENDENX_STATIC_DIR` | `frontend/dist` | built UI to serve |
| `VITE_API_URL` | empty | frontend only, when the UI is hosted apart from the API |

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

Python services are read with the AST; other languages fall back to contracts, manifests and compose. See `docs/KNOWN_LIMITATIONS.md`.

## Project layout

```
backend/   FastAPI app, analysis engine, tests, ShopLite sample
frontend/  React + TypeScript + Vite + Tailwind + React Flow + Recharts
docs/      ARCHITECTURE, IMPLEMENTATION_PLAN, KNOWN_LIMITATIONS
Dockerfile, docker-compose.yml, .env.example, start.sh, start.bat
```

## API

`GET /api/health` · `GET /api/dashboard` · `POST/GET /api/projects` · `GET/DELETE /api/projects/{id}` · `POST /api/projects/{id}/upload` · `POST /api/projects/{id}/rescan` · `POST /api/projects/{id}/analyze` · `GET /api/analyses/{id}` · `GET /api/analyses/{id}/report[?format=pdf|json]` · `GET /api/analyses/{id}/graph` · `GET /api/samples` · `GET /api/samples/diff?branch=` · `GET /api/github/status`. Interactive docs at `/docs`.
