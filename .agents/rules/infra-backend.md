---
trigger: glob
globs: "**/backend/**/*.py"
---

# Backend Infrastructure Conformance

Before creating or editing backend Python files, read and strictly obey:
- @.harness/infra/core.md
- @.harness/infra/backend.md

Ensure all directory boundaries (zero direct DB access from routes), approved dependencies, typed Pydantic schemas, and `Usage:` docstring contracts are respected.

