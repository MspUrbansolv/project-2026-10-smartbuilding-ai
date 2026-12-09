# Core Infrastructure Blueprint

## 1. Stack Lock
- **Repository Structure:** Monorepo with `model/app` and `backend/app` domains (no UI).
- **Knowledge Graph:** Deterministic Tree-sitter index in `.harness/graph.json` (read-only for LLMs; never hand-edited).
- **Documentation Standard:** Every exported symbol carries a 1-sentence summary plus `Usage:` (Python).
- **Environment Config:** Strictly loaded from environment variables via typed settings schemas (never committed `.env` secrets).

## 2. Directory Boundaries

| Directory | Allowed Contents | Forbidden Imports |
| :--- | :--- | :--- |
| `model/app` | Domain models, ML/simulation logic, inference pipelines, model schemas | `backend` |
| `backend/app` | API services, routes, schemas, repositories, orchestration | — |

## 3. Approved Dependencies (Use First)
- **Date/Time:** `python-dateutil` / stdlib `datetime`.
- **Schema Validation:** `pydantic` v2.
- **Testing:** `pytest`.
- **Linting/Formatting:** `ruff`.

## 4. Architectural Patterns
- **Modular File Cap:** Keep files cohesive and split modules exceeding ~250 lines into focused submodules with clean barrel exports (`index.ts` / `__init__.py`).
- **Standard Error Envelope:** All API errors return `{ "code": string, "message": string, "details": object | null }`.
- **Structured Logging:** Emit structured key-value logs; never dump raw stack traces or credentials to API responses.
- **Minimal Diff:** Reuse installed dependencies and indexed internal symbols before introducing net-new helpers.

## 5. Hard Prohibitions
- Zero untyped `any` across API or persistence boundaries.
- Zero hardcoded secrets, API keys, tokens, or environment-specific URLs in source code.
- Zero direct database access from UI components or HTTP route handlers (always route through service/repository layers).
- Zero manual edits to `.harness/graph.json`, `PROJECT_MAP.md`, or `.harness/maps/*.md`.

