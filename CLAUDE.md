# CLAUDE.md

Guidance for AI coding agents working in this repository.

## What this is

DependenX: change impact analyzer for microservice repos. Backend FastAPI (`backend/`), frontend React + Vite (`frontend/`). Read `docs/ARCHITECTURE.md` first.

## Commands

```bash
cd backend && source .venv/bin/activate && pytest             # must stay green
cd backend && uvicorn app.main:app --reload --port 8000
cd frontend && npm run build                                  # tsc --noEmit + vite build, must pass
cd frontend && VITE_API_URL=http://127.0.0.1:8000 npm test    # with the API running
```

## Rules

- The engine (`backend/app/engine/`) must never import or execute code from an analyzed repository. Parse with `ast`, `yaml`, `json` only; SQL (`engine/database.py`), `.proto` files and Go/JS/C#/Java code (`engine/grpc.py`) are read as text with regular expressions and never run or compiled.
- Every claim in a report needs `Evidence(file, line, snippet, kind, side)`. If there is no evidence, don't make the claim.
- Use "may be affected" wording. "No impact detected" is never "safe".
- Graph edges point provider → consumer.
- Risk score is not a probability; keep factors explained.
- Git subprocesses go through `engine/sources.py` helpers (safe flags). Archive extraction goes through `safe_extract_zip` / `safe_extract_tar`.
- The GitHub token stays server-side. Never return it from an endpoint or send it to the frontend.
- When you change engine behaviour, update the expectations in `backend/tests/` (ShopLite and Online Boutique) and the demo walkthrough in `README.md`, then regenerate the recorded demo with `cd backend && python scripts/record_demo.py`.
- The AI layer (`services/ai.py`) only rewords engine evidence. It never decides which services are affected. The Gemini key stays server-side like the GitHub token.
- Frontend: all API calls go through `src/lib/api.ts`; colors and fonts come from the theme tokens in `src/index.css`.
