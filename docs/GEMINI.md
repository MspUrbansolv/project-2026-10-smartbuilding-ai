# Workspace Agent Harness

## Source of Truth Pointers
- Stack, adapters, and operational commands: @.harness/manifest.json
- High-level structure index: @PROJECT_MAP.md
- Full knowledge graph (query via CLI only): @.harness/graph.json
- Review backlog: @.harness/reviews/RECOMMENDATIONS.md

## Mandatory Execution Order
1. **Orient:** Read @.harness/manifest.json before scaffolding or implementing features. Load only the matching blueprints under `.harness/infra/`.
2. **Navigate via Graph:** Never scan the repository blindly. Read @PROJECT_MAP.md or query `.harness/graph.json` via the `graph-navigator` skill (`query_graph.py`) to locate files, upstream callers (`used_by`), and downstream dependencies (`uses`). Never read raw `graph.json` directly.
3. **Reuse Gate:** Follow `.agents/rules/reuse-gate.md` before writing new code. Include a 3-line **Reuse Evidence** block in every implementation plan.
4. **UI/UX Standard:** For any user-facing screen, layout, token, or component, activate `ui-ux-pro-max` before writing markup or styles.
5. **Inline Documentation Contract:** Every exported function, class, hook, schema, endpoint, or component MUST include a concise docstring (Python) or JSDoc (TypeScript) containing a 1-sentence description and an explicit usage example (`Usage: ...` in Python, `@usage ...` in JSDoc). Never edit `graph.json` or `PROJECT_MAP.md` manually.
6. **Blast-Radius Gate:** Before changing the signature of any symbol with 3 or more `used_by` callers, run `query_graph.py impact` and list all affected callers in your plan.
7. **Graph Sync Fallback:** If editing code in an environment where the `Stop` hook did not fire automatically, run `~/.harness-venv/bin/python ~/.gemini/config/plugins/antigravity-harness/skills/graph-navigator/scripts/index_graph.py --workspace . --incremental --render-maps` before concluding the task.
8. **Phase Completion Tracking:** Track milestone progress in `SPEC.md` Section 7; mark a phase `- [x]` (`Status: PASSED (<YYYY-MM-DD>)`) only after its exit checks and `/review-board full` return `board_verdict: "approved"`.
9. **Project `README.md` Contract:** `README.md` starts empty on `/scaffold-app`. As you complete phases, update `README.md` with: (1) a brief explanation of the repo, (2) a **Metrics** section with metric titles and image placeholders (`![Metric Title](./docs/metrics/...)`) for the user to fill in later, and (3) references to `docs/SETUP.md` (how to prepare), `docs/RUNNING.md` (how to run), `PROJECT_MAP.md`, and all domain markdown files under `.harness/maps/*.md` (wrapped in `<!-- HARNESS:DOMAIN_MAPS:START -->` / `<!-- HARNESS:DOMAIN_MAPS:END -->` so `render_maps.py` keeps them synced).

