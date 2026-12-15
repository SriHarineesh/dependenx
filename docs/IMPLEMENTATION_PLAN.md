# Implementation plan and status

| # | Milestone | Status |
|---|---|---|
| 1 | Sample system: ShopLite, 5 services, OpenAPI, one event, manifests, compose, 4 change scenarios as git branches | Done |
| 2 | Scanner and Python AST dependency extraction | Done |
| 3 | Contract diff (OpenAPI, events, shared models, handler keys, config) with rename detection | Done |
| 4 | Graph, direct/indirect/potential impact with field propagation and cycle safety | Done |
| 5 | Risk score with explained factors and configurable weights | Done |
| 6 | Test recommendations and corrective actions | Done |
| 7 | FastAPI API, persistence (SQLite / PostgreSQL), background runs with step progress | Done |
| 8 | Inputs: branches, diff, ZIP upload, GitHub PR/branches | Done (GitHub verified against a fake GitHub API in tests; not live from the build machine) |
| 9 | PDF + JSON export | Done |
| 10 | Frontend: landing, dashboard, projects, workspace, results, explorer | Done |
| 11 | Tests: 35 backend (pytest), 10 frontend (Vitest, incl. live UI end-to-end) | Done |
| 12 | Docker image + compose with PostgreSQL | Written; not run on the build machine (no Docker daemon) |

## Next steps after the hackathon

1. JavaScript/TypeScript and Java call extraction (tree-sitter).
2. gRPC/protobuf and AsyncAPI contract diffs.
3. GitHub App / Action that comments the impact summary on pull requests.
4. Runtime traces (OpenTelemetry) to confirm or reject static edges.
5. Per-team risk weight profiles and history of risk per service.
