# Known limitations

DependenX is static analysis. It reports evidence it can see and labels how sure it is. These are the gaps you should know about when presenting or using it.

## What it can't see

- **Languages other than Python** are not parsed for calls. Services in other languages still contribute their OpenAPI contracts, manifests and compose wiring, so they appear as *potential* consumers rather than confirmed ones.
- **Dynamic URLs and reflection**: a URL built from runtime config, a service registry lookup or `getattr` dispatch is not resolved.
- **Values passed through many local variables or helper functions** beyond the patterns in `engine/pyast.py` (direct reads, fetcher functions returning `resp.json()`, dict/kwargs propagation) may be missed.
- **Message brokers** are recognised through the `publish_event` / `@subscribe` pattern and event schema files. Other broker client APIs need an adapter.
- **gRPC, GraphQL and AsyncAPI** are not diffed.
- **SQL** is read with regular expressions, not a full SQL parser. It handles `CREATE TABLE`, `ALTER TABLE ... RENAME/ADD/DROP COLUMN` and column names in `SELECT/INSERT/UPDATE` that sit in Python string literals or `.sql` files. ORMs, query builders and SQL assembled at runtime are not followed. `SELECT *` is reported as *possible*, never *confirmed*.
- **AI explanations** only reword what the engine found. Without `GEMINI_API_KEY` they are rule-based. The live Gemini call was not tested from the build machine.
- **Runtime-only behaviour** (feature flags, config served at runtime, traffic that never appears in code) is invisible.

## How to read results

- *Directly affected* means code reads the changed element. It doesn't prove a failure at runtime (there may be a fallback).
- *Indirectly affected* is an inference that the value flows on through another service.
- *No impact detected* is not a guarantee of safety.
- The risk score is a weighted heuristic, **not a probability** of failure. Weights are in `backend/app/engine/risk.py` and can be overridden.

## Prototype limits

- Analyses run as in-process background tasks. A server restart during a run leaves it `running`; start it again. A queue (Celery/RQ) is the production answer.
- No authentication or multi-user permissions. Run it locally or behind your own auth.
- GitHub: public repos work without a token at 60 requests/hour. Private repos need `DEPENDENX_GITHUB_TOKEN`. Forked PRs are supported through the compare API. The GitHub path was tested against a fake GitHub API; live calls to api.github.com could not be made from the build machine.
- Docker files are written but were not run on the build machine because it has no Docker daemon. The non-Docker path and PostgreSQL were both tested there.
- Upload limit 50 MB, extraction limit 200 MB / 20,000 files by default.
- Large monorepos are scanned in full on each analysis; there is no incremental cache yet.
