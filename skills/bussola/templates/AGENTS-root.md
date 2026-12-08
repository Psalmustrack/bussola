# <Project Name> — Agent Instructions

> Short root index (< 150 lines): loaded every session. Put **only** what cannot be deduced from reading the code.
> For Claude Code, create a root `CLAUDE.md` with a single line: `@AGENTS.md`.

## Workflow

- **Production branch:** `main` (clean merges only from the active integration branch after full verification).
- **Active integration branch:** `dev/<area>` (live status in [`docs/WORKBOARD.md`](docs/WORKBOARD.md)).
- **Task branches:** one topic per branch in its own git worktree (`feat/`, `fix/`, `chore/`). Two agents never touch the same files concurrently.
- **Single-lane files (never edit in parallel across two worktrees):** DB migrations, dependencies/lockfiles, and shared core files (`<e.g. app/models.py, app/config.py, pyproject.toml>`) always go on one branch at a time, with coordinator approval + full test suite.

## Exact Commands & Red Zone

- **Single module tests:** `<exact command>`
- **Pre-commit check:** `<linter + targeted tests + doc check>`
- **Full suite** (only for migrations, dependencies, shared files, or release): `<exact command>`
- **Red zone (NEVER touch in tests):** `<e.g. live DB port :5432 (use test DB :55432), customer data folder, paid external APIs>`.

## Non-Negotiable Rules

- **The Compass orients, the code is truth:** before writing code or tests involving constants, status codes, field names, or schema versions, verify the live value in code. A card line contradicted by code is always fixed in the same branch if the card is inside write scope (even if outside the task goal); if it is out of scope or ambiguous, report it under Open questions.
- No new dependencies without explicit approval.
- No secrets, API keys, or real customer data in the repository.
- <add 2–3 real security or architectural invariants of this repository>

## Live Documentation Map

> Before touching a module, read `<module-dir>/AGENTS.md`.
> **`docs/history/` is historical archive (excluded in `.ignore`): DO NOT read it at startup.**

| Document | Contents |
|---|---|
| [`docs/WORKBOARD.md`](docs/WORKBOARD.md) | Current state, priorities, active branches/worktrees |
| [`docs/GLOSSARY.md`](docs/GLOSSARY.md) | Exact domain terms and forbidden synonyms |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Active decisions (one dated row; replaced when changed) |
| [`docs/CODE-MAP.md`](docs/CODE-MAP.md) | Code-generated listings (routes, config, CLI, jobs) |
