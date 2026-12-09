# Frontend Infrastructure Blueprint

## 1. Stack Lock
- **Framework:** React 19 + TypeScript (strict mode) + Vite.
- **Styling:** Semantic CSS custom properties (`tokens.css` 3-tier tokens) + Radix UI primitives.
- **Validation & Data:** `zod` for runtime response/form validation, `@tanstack/react-query` for server state, `zustand` for client UI state.
- **Package Manager:** `pnpm` (or project lockfile manager).

## 2. Directory Boundaries

| Directory | Allowed Contents | Forbidden Imports |
| :--- | :--- | :--- |
| `frontend/src/components` | Reusable presentational & primitive UI components | `frontend/src/pages`, `frontend/src/api` |
| `frontend/src/hooks` | Custom React hooks wrapping queries or UI state | `frontend/src/pages` |
| `frontend/src/api` | Typed HTTP client wrappers and Zod response parsers | `frontend/src/components`, `frontend/src/pages` |
| `frontend/src/pages` | Route-level views composing components and hooks | `backend` |

## 3. Approved Dependencies (Use First)
- **Date Formatting & Relative Time:** `date-fns` (`formatDistanceToNow`, `format`, `parseISO`).
- **Accessible UI Primitives:** `@radix-ui/react-*` (dialog, dropdown-menu, tabs, select, switch, tooltip, toast).
- **Icons:** `lucide-react` (functional icons only—no decorative slop).
- **Forms & Validation:** `react-hook-form` + `@hookform/resolvers` + `zod`.
- **Tables & Data Grids:** `@tanstack/react-table`.

## 4. Architectural Patterns
- **Token-Only Styling:** Components reference semantic or component tokens (`var(--bg-surface)`, `var(--ink-primary)`, `var(--space-4)`) defined in `ui_design_system.tokens_file`.
- **4-State Views:** Every async data screen explicitly renders loading skeleton, actionable empty state, recoverable inline error state, and populated state.
- **Barrel Exports:** Expose public UI primitives through `frontend/src/components/index.ts` and document every exported component/hook with JSDoc + `@usage`.
- **File Split Threshold:** Split components or hooks exceeding 250 lines into focused subcomponents/hooks.

## 5. Hard Prohibitions
- Zero raw hex color literals or magic pixel offsets inside component stylesheets or inline styles.
- Zero `alert()`, `confirm()`, or `prompt()` calls in production UI.
- Zero untyped `any` in API clients, props, or store actions.
- Zero clickable `<div>` / `<span>` elements without semantic button/link elements and visible `:focus-visible` states.

