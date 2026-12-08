# Delegation Brief (5 Fixed Fields)

- **Goal (2–3 lines):** what must work when done and what is **OUT of scope** for now.
- **Pointers to read:** `<file:lines>`, `<module-dir>/AGENTS.md`, `docs/GLOSSARY.md`.
- **Allowed write scope** *(one entry per line in `.bussola-scope`, never comma-separated)*:
  - `<e.g. app/module/>`
  - `<e.g. tests/module/>`
  *(do not touch shared files or other modules without asking)*
- **Guardrails:** no new dependencies, no `git push`, no secrets/real user data, no brittle tests.
- **Anti-loop circuit breaker:** max 3 attempts on any error/failing test; if still failing or needing files outside scope, stop immediately with status `BLOCKED` and the exact error.
- **Verification and branch commit:** `<test/linter command>` + `check_scope.py --base <base> --allow <scope> --check-drift`; once all checks are green, create **one clean commit on the task branch** (no merge, no push).

> **Coordinator note before merge:** the real-time hook covers `Write`/`Edit`, not `Bash` commands or external MCP file-writing tools. Before merging the branch, always re-run `check_scope.py --base <base> --allow <scope>` taking `--allow` from this brief (never trusting `.bussola-scope` inside the worktree alone).

---

## Required Handoff Format

- **Done:** …
- **Files:** …
- **Tests (command + result):** …
- **Not done:** …
- **Open questions:** …
