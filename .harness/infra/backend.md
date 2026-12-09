# Backend Infrastructure Blueprint

## 1. Stack Lock
- **Runtime & Framework:** Python 3.11+ + FastAPI + Uvicorn.
- **Validation & Settings:** Pydantic v2 (`BaseModel`, `pydantic-settings`).
- **Persistence:** SQLAlchemy 2.x (async or sync session injected via dependency injection) + Alembic migrations.
- **Linting & Tests:** `ruff` + `pytest` + `httpx` AsyncClient/TestClient.

## 2. Directory Boundaries

| Directory | Allowed Contents | Forbidden Imports |
| :--- | :--- | :--- |
| `backend/app/routes` | Thin FastAPI routers, auth dependencies, HTTP status mapping | `backend/app/db`, `backend/app/repositories` |
| `backend/app/services` | Domain business logic, orchestration, permission checks | `backend/app/routes` |
| `backend/app/repositories` | Database queries and ORM mapping only | `backend/app/routes`, `backend/app/services` |
| `backend/app/schemas` | Pure Pydantic request/response DTOs and domain models | `backend/app/routes`, `backend/app/repositories`, `backend/app/db` |

## 3. Approved Dependencies (Use First)
- **Validation & Serialization:** `pydantic` v2, `pydantic-settings`.
- **Auth & Crypto:** `pyjwt`, `argon2-cffi` / `passlib`, `cryptography` (never hand-roll crypto or JWT parsing).
- **HTTP Client:** `httpx`.
- **Logging:** `structlog` or standard structured logging.
- **Retry / Resilience:** `tenacity`.

## 4. Architectural Patterns
- **Layered Request Flow:** `Route -> Auth Dependency + Pydantic Schema -> Service -> Repository -> DB`.
- **Error Envelope:** Raise typed domain exceptions translated by a centralized exception handler into `{ "code": ..., "message": ..., "details": ... }`.
- **Dependency Injection:** Inject DB sessions, auth principals, and external clients via FastAPI `Depends(...)` so services remain unit-testable.
- **Inline Docs:** Every exported route, service function, repository method, and schema includes a 1-sentence docstring + `Usage:` line.

## 5. Hard Prohibitions
- Zero direct SQL/ORM queries inside `backend/app/routes`.
- Zero unauthenticated state-mutating endpoints (every write route must declare an explicit auth dependency or document why it is public).
- Zero raw unvalidated `dict` request bodies on POST/PUT/PATCH endpoints—always bind a Pydantic `BaseModel`.
- Zero hardcoded secrets, JWT signing keys, or database credentials.

