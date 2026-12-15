# Architecture

```
 Browser (React SPA)
   │  fetch /api/*            (no secrets in the browser)
   ▼
 FastAPI  ── api/ (projects, analyses, misc) ── services/ (projects, runner, report_pdf)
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
3. **Service discovery** (`services`): `engine/scanner.py` finds services (folders with an OpenAPI file or `dependenx.yaml`), their tokens (names, keys, compose service names, env vars), event schemas and compose environment.
4. **Dependency extraction** (`dependencies`): `engine/pyast.py` walks each service's Python AST:
   - HTTP calls (`client.get/post/...`) whose URL is an f-string or concatenation on a base variable or host that resolves to a service; matched to an OpenAPI operation → `http` dependency, *confirmed*.
   - "fetcher" functions that return `resp.json()` are discovered in two passes so `user = await fetch_user(id)` is tracked.
   - field reads `x["f"]` / `x.get("f")` on fetched values, and propagation of a read value into a returned dict, kwargs or a published event (used for indirect impact).
   - `@subscribe("event")` handlers and `publish_event("event", {...})` producers → `event` dependencies.
   - shared model imports → `shared_model`.
   - Manifests (`depends_on`) → `declared`; compose env pointing at another service → `config`. These upgrade to confirmed when code agrees.
   `engine/graph.py` builds a NetworkX DiGraph. **Edges point provider → consumer**, the direction impact travels.
5. **Impact tracing** (`impact`): `engine/contracts.py` diffs OpenAPI, events, shared models, handler return keys, published keys and config, producing `Change` findings (`C1`, `C2`, …) with before/after evidence. `engine/impact.py` then, per change:
   - **direct**: a consumer whose code reads the changed element on that channel (file + line).
   - **indirect**: the consumer propagates the value into its own output; follow to *its* consumers that read the propagated field (expanded to endpoints sharing the response schema). Depth limit 6, cycle-safe.
   - **potential**: a declared/config dependency with no code call seen.
   - **unaffected**: reachable but nothing reads the changed element (with a note), or no path at all.
6. **Risk scoring** (`risk`): `engine/risk.py` sums severity of the worst breaking change (or a reduced share when nobody consumes it), consumers by kind × evidence confidence (capped), and the highest criticality among affected services; clamps to 0 to 100. Each factor is returned with its points and reason.
7. **Report** (`report`): `engine/recommend.py` builds tests and corrective actions; `engine/analyzer.py` assembles the JSON report and graph; the runner stores them and the PDF is rendered on demand with ReportLab.

## Data model

`Project` (source type, repo path, GitHub repo, architecture graph JSON) → `ServiceRecord`, `DependencyRecord` (rescanned on upload) → `Analysis` (id `AN-XXXXXXXXXX`, status, steps JSON, risk, summary, report JSON, graph JSON). Tables are created on start (`create_all`); `SCHEMA_VERSION` guards report shape.

## Frontend

React 19 + TypeScript + Vite + Tailwind v4, shadcn-style components (Radix primitives), React Flow for graphs (client-side layered layout from the backend's nodes and edges), Recharts for dashboard charts. Pages: Landing, Dashboard, Projects, Project detail, Analyze, Analysis result, Explorer. `src/lib/api.ts` is the only place that talks to the backend.

Graph encoding: node color by state (changed blue, direct red, indirect amber, potential violet, unaffected grey); edge style by confidence (solid confirmed, dashed inferred, dotted declared); impact path edges are colored and animated.

## Security

- ZIP/TAR: rejects absolute paths and `..`; never creates symlinks, hard links or device files (only regular files are written); enforces size and file-count limits and checks that headers do not lie about size; strips a single top folder.
- Uploaded `.git`: config overwritten with a minimal safe one, hooks and `info/attributes` deleted before any git command.
- Git commands: `core.hooksPath=/dev/null`, `core.fsmonitor=false`, `protocol.file.allow=never`, `diff.external=` and no system/global config.
- Nothing from an analyzed repository is imported or executed; Python is parsed with `ast` only.
- GitHub token lives in server settings only; the API reports whether one is configured, never its value.
