# Architecture

```
 Browser (React SPA)
   │  fetch /api/*            (no secrets in the browser)
   ▼
 FastAPI  ── api/ (projects, analyses, misc, blueprint) ── services/ (projects, runner, report_pdf, ai)
   │                                               │
   │                                               ├─ sources.py   git archive / git apply / safe zip+tar / GitHub tarball
   │                                               └─ engine/      pure analysis, no I/O beyond reading snapshot folders
   ▼
 SQLAlchemy ── SQLite (default) or PostgreSQL
```

## Flow of one analysis

`POST /api/projects/{id}/analyze` stores an `Analysis` row (status `queued`, seven pending steps) and schedules `services/runner.run_analysis` as a FastAPI background task. The UI polls `GET /api/analyses/{id}` every 500 ms and shows each step as it changes.

1. **Repository inspection** (`inspect`): make two snapshot folders.
   - branches: `git archive <ref>` for base and head (hooks, fsmonitor, external diff and file protocol disabled; global/system git config ignored).
   - diff: copy the project files, `git apply` the pasted patch into a copy after validating every path.
   - github: download both tarballs through the REST API and extract them safely.
2. **Change detection** (`changes`): list changed files (git name-status, parsed patch, or GitHub compare).
3. **Service discovery** (`services`): `engine/scanner.py` finds services (folders with an OpenAPI file or `dependenx.yaml`), their tokens (names, keys, compose service names, env vars), event schemas, compose environment and SQL files. `engine/database.py` reads `CREATE TABLE` / `ALTER TABLE` in a service's migrations to learn which tables it owns.
4. **Dependency extraction** (`dependencies`): `engine/pyast.py` walks each service's Python AST:
   - HTTP calls (`client.get/post/...`) whose URL is an f-string or concatenation on a base variable or host that resolves to a service; matched to an OpenAPI operation → `http` dependency, *confirmed*.
   - "fetcher" functions that return `resp.json()` are discovered in two passes so `user = await fetch_user(id)` is tracked.
   - field reads `x["f"]` / `x.get("f")` on fetched values, and propagation of a read value into a returned dict, kwargs or a published event (used for indirect impact).
   - `@subscribe("event")` handlers and `publish_event("event", {...})` producers → `event` dependencies.
   - shared model imports → `shared_model`.
   - SQL in Python string literals and `.sql` files (read as text with regular expressions, never run) → `database` dependency from the table's owner to each service that queries it, with the columns it names (`SELECT *` means "every column").
   - Manifests (`depends_on`) → `declared`; compose env pointing at another service → `config`. These upgrade to confirmed when code agrees.
   `engine/graph.py` builds a NetworkX DiGraph. **Edges point provider → consumer**, the direction impact travels.
5. **Impact tracing** (`impact`): `engine/codediff.py` lists changed files with added/removed lines and changed Python function signatures (AST). `engine/contracts.py` diffs OpenAPI, events, shared models, handler return keys, published keys, config and database columns, producing `Change` findings (`C1`, `C2`, …) with before/after evidence. `engine/impact.py` then, per change:
   - **direct**: a consumer whose code reads the changed element on that channel (file + line).
   - **indirect**: the consumer propagates the value into its own output; follow to *its* consumers that read the propagated field (expanded to endpoints sharing the response schema). Depth limit 6, cycle-safe.
   - **potential**: a declared/config dependency with no code call seen.
   - **unaffected**: reachable but nothing reads the changed element (with a note), or no path at all.
   Each service also gets a finding: *confirmed* (code reads the changed element), *possible* (depends on it, no direct reference, or `SELECT *`), *compatible* (depends on it, change is additive), *none*, and its own risk (high/medium/low). These form `impact_table`.
6. **Risk scoring** (`risk`): `engine/risk.py` adds five factors: breaking API change (max 30), affected dependents (20), schema incompatibility (20), critical service dependency (15) and missing tests (15). LOW 0 to 29, MEDIUM 30 to 59, HIGH 60 to 100. Each factor is returned with its points, maximum and reason. It is a review-priority signal, not a probability.
7. **Report** (`report`): `engine/recommend.py` builds unit, integration and contract tests and suggested code changes; `engine/explain.py` writes the rule-based explanation and `services/ai.py` optionally rewords it with Gemini (only the evidence is sent; the engine's findings are never changed by the AI); `engine/analyzer.py` assembles the JSON report and graph; the runner stores them and the PDF is rendered on demand with ReportLab.

## gRPC and polyglot repositories

`engine/grpc.py` adds gRPC support without compiling anything:

- `.proto` files are parsed as text: messages with field names, types and numbers, services and rpcs. Library protos (`package grpc.*`) are skipped, and the shortest path wins when a proto is copied into several services.
- Services are found by manifests, OpenAPI files or, in polyglot repos, a `src/<name>/` folder with a Dockerfile. Go, Node.js, C# and Java files are kept as text; generated code (`genproto/`, `*.pb.go`, `*_pb2*.py`) is ignored.
- Who **serves** a gRPC service: `RegisterXServer`, `add_XServicer_to_server`, `X.service`, `X.XBase`, `XImplBase`. Who is a **client**: `NewXClient`, `XStub(`, `new XClient(`, `XGrpc.new…Stub`. Each client gives a `grpc` edge with the file and line.
- Kubernetes Deployments add `config` edges from `*_ADDR` style environment variables.
- Diff per touched proto file: renamed field (same number, new name), removed field, changed type or number, removed or changed rpc, removed message, added field or rpc. Copies of one change in several proto files are reported once.
- Trace: a consumer is *direct, confirmed* when its code uses the generated accessor of the changed field (`GetPriceUsd()`, `.price_usd`, `priceUsd`, `getPriceUsd()`) or calls the removed rpc. A service that talks to the provider but never touches the element gets a *checked* note.

## Any language (`engine/polyglot.py`)

- **Services**: besides manifests and OpenAPI files, a folder with its own build file (Dockerfile, pom.xml, package.json, go.mod, Cargo.toml, *.csproj, Gemfile, composer.json, mix.exs ...) that holds code is a service; the topmost wins and folders such as docs/, k8s/ and scripts/ are skipped. docker-compose build folders count too, and image names map onto folders. A single-app repository is one service.
- **Dependencies** (text, every language and config file): a URL whose host is another service (`http://catalogue:8080/product/`, `lb://customers-service`), an address variable (`CART_HOST`, `QUOTE_ADDR`) in code or config, a `@FeignClient`, and compose `depends_on`. Pairs already found by the Python, SQL or gRPC readers keep that evidence.
- **Changes without a contract**: from the changed lines, a renamed or removed field definition (Go struct tag, Java/C# property, Kotlin/Swift val, Rust struct field, JSON/JS/PHP/Ruby key, serialization annotations) and a removed HTTP route. Confidence medium.
- **Trace**: services that depend on the provider and name the old field or route in their code are direct with file and line; the others are possible.
- **Always finishes**: every reader and comparison runs inside a guard. A failure becomes a warning in the report and the other steps continue. Each report has `coverage`: the languages read, how, and file types not read.

## Blueprint API

`api/blueprint.py` adds the names from the project blueprint on top of the same runner: `POST /api/repositories/upload` (a ZIP makes a project; a `.diff` starts an analysis on an existing project), `POST /api/analysis/start`, `GET /api/analysis/{id}`, `/api/dependencies/{id}`, `/api/impact/{id}`, `/api/reports/{id}`, `/api/history` and `/api/history/compare?a=&b=`.

## Sign-in

`api/auth.py` and `services/auth.py`: Google Identity Services gives the browser an ID token; the server checks it with Google's tokeninfo endpoint (audience = `GOOGLE_CLIENT_ID`, issuer, expiry, verified email), upserts a `User` and sets an HMAC-signed HttpOnly cookie. The signing key is `SECRET_KEY` or a random key stored once in `app_settings`. An optional middleware (`DEPENDENX_REQUIRE_LOGIN`) returns 401 for API routes without a session.

## Data model

`Project` (source type, repo path, GitHub repo, architecture graph JSON) → `ServiceRecord`, `DependencyRecord` (rescanned on upload) → `Analysis` (id `AN-XXXXXXXXXX`, status, steps JSON, risk, summary, report JSON, graph JSON). Tables are created on start (`create_all`); `SCHEMA_VERSION` guards report shape.

## Frontend

React 19 + TypeScript + Vite + Tailwind v4, shadcn-style components (Radix primitives), React Flow for graphs (client-side layered layout from the backend's nodes and edges), Recharts for dashboard charts. Pages: Landing, Dashboard, Repository (Analyze), Projects, Project detail, History (with compare), Analysis result (tabs: overview, change workspace, dependency graph, impact results, AI recommendations, risk, evidence), Explorer. `src/lib/api.ts` is the only place that talks to the backend.

Graph encoding: by default node colour by risk (high red, medium orange, low green); the `colour` toggle switches to state colours (changed blue, direct red, indirect amber, potential violet, unaffected grey); edge style by confidence (solid confirmed, dashed inferred, dotted declared); impact path edges are colored and animated.

## Security

- ZIP/TAR: rejects absolute paths and `..`; never creates symlinks, hard links or device files (only regular files are written); enforces size and file-count limits and checks that headers do not lie about size; strips a single top folder.
- Uploaded `.git`: config overwritten with a minimal safe one, hooks and `info/attributes` deleted before any git command.
- Git commands: `core.hooksPath=/dev/null`, `core.fsmonitor=false`, `protocol.file.allow=never`, `diff.external=` and no system/global config.
- Nothing from an analyzed repository is imported or executed; Python is parsed with `ast`, SQL is read as text.
- The Gemini key, like the GitHub token, stays in server settings. Session cookies are HttpOnly, SameSite=Lax and Secure behind HTTPS; no Google client secret is used.
- GitHub token lives in server settings only; the API reports whether one is configured, never its value.
