# Antigravity Agent Harness — New Project Workflow Guide

## End-to-End Workflow (New Repo -> Business Analysis -> 2-Phase MVP -> Interactive Review)

1. **Create & initialize the new repo** — Create a clean git repo anywhere outside the harness source folder and open it in Antigravity.
   - Command: `mkdir my-app && cd my-app && git init`
2. **Bootstrap the harness** — Generate `GEMINI.md`, `SPEC_TEMPLATE.md`, `WORKFLOW_GUIDE.md`, `template/BENCHMARK.md`, `.agents/rules/`, `.harness/manifest.json`, `.harness/infra/*.md`, `.harness/graph.json`, and `PROJECT_MAP.md`.
   - Command: `/scaffold-app`
3. **Write your design plan (`SPEC.md`)** — Copy `SPEC_TEMPLATE.md` to `SPEC.md` and fill in your 7-section plan (or refine it interactively first).
   - Command: `/grill-me` or `/plan` *(optional)*
4. **Analyze from a business & market perspective** — Research live competitors, feature gaps, advantages, and generate `.harness/reviews/business-analyst_recommendations.json` (4 unique solutions per problem).
   - Command: `/analyze-business`
5. **Interview & apply business recommendations** — Pick your preferred solution per business problem (appending Q&A to `business-analyst_conversations.json`) and update `SPEC.md`.
   - Command: `/implement-business-analyst`
6. **Add local frontend template benchmark** — Paste your reference frontend source code into `template/` (gitignored & excluded from graph) and fill in `template/BENCHMARK.md` (**Keep / Change / Ignore**), then commit clean baseline.
   - Command: `git add . && git commit -m "chore: scaffold harness and spec"`
7. **Phase 1 — Build MVP Frontend** — Distill `template/` into `tokens.css` + `.harness/infra/frontend.md` and build the complete MVP frontend with typed mocks and 4 async states.
   - Prompt: `"Implement Phase 1 from @SPEC.md"`
8. **Review Phase 1 & implement chosen fixes** — Run the review board (which generates `{subagent_name}_recommendations.json` per active persona) and interactively choose fixes via `/implement-reviewer-*` (logging Q&A to `{subagent_name}_conversations.json`).
   - Commands: `/review-board full` -> `/implement-reviewer-designer`, `/implement-reviewer-engineer`, `/implement-reviewer-ceo`
9. **Exit Phase 1 & remove `template/`** — Once Phase 1 frontend is approved (your real `frontend/src/` is now indexed in `.harness/graph.json`), delete `template/` and commit.
   - Command: `rm -rf template && git add . && git commit -m "feat: complete phase 1 mvp frontend"`
10. **Phase 2 — Build Rest of MVP (Backend + Integration)** — Implement backend APIs, DB, auth, and wire Phase 1 frontend to real endpoints, then run full review & close findings.
    - Prompt: `"Implement Phase 2 from @SPEC.md"`
    - Commands: `/review-board full` -> `/implement-reviewer-qa`, `/implement-reviewer-engineer` -> `git add . && git commit -m "feat: complete phase 2 mvp"`
11. **Manual graph rebuild (when needed)** — Force a full AST graph + map rebuild after large pulls or rebases.
    - Command: `/sync-graph`

---

## Subagent Interactive Implementation Commands

Each subagent writes `.harness/reviews/{subagent_name}_recommendations.json` (4 unique solutions per problem) only when called. Use the matching command to run an interactive interview and log `(timestamp, problem, selected_option)` to `.harness/reviews/{subagent_name}_conversations.json`:

| Subagent | Producer Command | Interactive Interview & Implement Command |
| :--- | :--- | :--- |
| `business-analyst` | `/analyze-business` | `/implement-business-analyst` |
| `reviewer-ceo` | `/review-board full` | `/implement-reviewer-ceo` |
| `reviewer-designer` | `/review-board quick\|full` (UI diff) | `/implement-reviewer-designer` |
| `reviewer-engineer` | `/review-board quick\|full` | `/implement-reviewer-engineer` |
| `reviewer-qa` | `/review-board full` | `/implement-reviewer-qa` |
