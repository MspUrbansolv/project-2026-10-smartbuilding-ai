---
trigger: always_on
---

# Minimal Code & Reuse Gate

Before writing any net-new function, hook, utility, schema, or UI component, you MUST query the knowledge graph (`query_graph.py search`) and include a **3-line Reuse Evidence** block in your implementation plan:

```text
Reuse Evidence:
1. Graph query: `<exact query_graph.py search command run>`
2. Reused / extended: `<installed external_deps or existing internal symbol IDs>`
3. Net-new justification: `<why remaining new code is strictly necessary>`
```

## Third-Party Install Policy
- **Never hand-roll** security, authentication, cryptography, parsing, schema validation, or date/time math (e.g., relative timestamps, timezone conversions).
- Check `external_deps` via `query_graph.py search` or `query_graph.py deps` first and import installed libraries directly.
- If neither an installed dependency nor an existing internal symbol covers a non-trivial capability, propose adding a vetted package from `.harness/infra/*.md` in your plan and **wait for user approval** before installing it.

## Minimal Diff Discipline
- Generate only the code strictly required for the user's request.
- Do not introduce speculative abstractions, unused wrappers, or unsolicited refactors outside the task scope.

