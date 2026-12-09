# Cross-Stack Contracts Blueprint

## 1. Stack Lock
- **Backend Contract Source:** Pydantic v2 models in `backend/app/schemas/` generating OpenAPI 3.1.
- **Frontend Contract Mirror:** Zod schemas in `frontend/src/api/schemas/` (or generated TypeScript types in `shared/`).
- **Serialization:** Strict JSON over HTTPS; ISO-8601 UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ`).

## 2. Directory Boundaries

| Directory | Allowed Contents | Forbidden Imports |
| :--- | :--- | :--- |
| `backend/app/schemas` | Request/response DTOs, error envelopes, enums | `backend/app/routes`, `backend/app/db` |
| `frontend/src/api` | Typed API clients and Zod contract validators | `frontend/src/pages` |

## 3. Approved Dependencies (Use First)
- **Backend Schemas:** `pydantic` v2 (`ConfigDict(extra="forbid")` on strict request payloads).
- **Frontend Schemas:** `zod` (`schema.parse` / `schema.safeParse` at the API client boundary).

## 4. Architectural Patterns
- **Unified Error Envelope:** Every non-2xx response uses:
  ```json
  { "code": "VALIDATION_ERROR", "message": "Human-readable summary", "details": {} }
  ```
- **Pagination Contract:** List endpoints return `{ "items": [...], "total": number, "limit": number, "offset": number }`.
- **Versioned Routes:** Prefix all API routes under `/api/v1/...`.
- **Blast-Radius Verification:** Run `query_graph.py impact --target <schema_id>` before renaming or removing fields on any shared DTO.

## 5. Hard Prohibitions
- Zero untyped `any` or unvalidated `as MyType` casts on API responses.
- Zero breaking field renames/removals without updating both backend Pydantic models and frontend Zod schemas in the same change.
- Zero leaking internal DB primary keys, password hashes, or stack traces in response DTOs.

