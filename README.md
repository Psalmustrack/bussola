# Bussola

**A zero-dependency documentation, scope-guard, and anti-compaction toolkit for AI coding agents.**

*Bussola* (Italian for *compass*) keeps repositories readable for both humans and coding agents (Claude Code, Claude Desktop, Codex, Gemini CLI, Cursor, Grok) with minimal context overhead.

---

## Why Bussola?

Most agent setups fail in the same four ways:
1. **Bloated docs that lie:** sprawling markdown files drift away from code and waste thousands of tokens every session.
2. **Scope creep across parallel agents:** agents edit shared or unrelated files when working in parallel worktrees.
3. **Amnesia after context compaction:** long sessions lose track of the active branch, scope, and task queue.
4. **Rule accumulation:** instructions only grow and never get pruned.

Bussola fixes all four with **plain Markdown + pure Python 3.11+ standard-library scripts** (no Node runtime, no database, no external packages).

```text
Root AGENTS.md (< 150 lines)          ← loaded every session (+ CLAUDE.md -> @AGENTS.md)
├── docs/WORKBOARD.md                 ← live branch/worktree state (reloaded after /compact)
├── docs/DECISIONS.md                 ← 1 dated row per active decision (replaced, never appended)
├── docs/GLOSSARY.md                  ← exact domain terms + forbidden synonyms
├── docs/history/                     ← append-only archive, excluded in .ignore
└── <module>/AGENTS.md (40–100 lines) ← purpose, invisible rules, traps, exact test command
```

**Golden rule:** *The Compass orients, the code is truth.* Never blindly trust a doc card over live code — verify constants, status codes, and field names in code, and update the card in the same branch when it drifts.

---

## What's Included

- **Skill instructions:** [`skills/bussola/SKILL.md`](skills/bussola/SKILL.md) — 5-step workflow (read-only audit → tiered docs → mechanical checks → scoped execution → periodic Gardener pruning), including **Day 0 mode** for new repos and **Lite mode** for small repos.
- **Templates (`skills/bussola/templates/`):**
  - `AGENTS-root.md`, `AGENTS-module.md`, `WORKBOARD.md`, `DECISIONS.md`, `GLOSSARY.md`, `DELEGATION-BRIEF.md`, `bussola-scope.example`, `HOOKS-claude.json`
- **Zero-dependency Python scripts (`skills/bussola/scripts/`):**
  - `check_doc.py` — validates live Markdown links & directory-qualified backtick paths, module `AGENTS.md` coverage (`--skip-module` for explicit exemptions), and card length.
  - `check_scope.py` — enforces branch write scope on `git diff --no-renames` and `git status` (catches `git mv` from forbidden to allowed areas, supports non-ASCII filenames via `core.quotePath=false`, plus `--check-drift` for non-blocking card-drift warnings).
  - `hook_scope.py` — Claude Code `PreToolUse` hook (~25 ms) that blocks out-of-scope `Write`/`Edit` calls in real time (including root-to-worktree writes), while allowing `.bussola-checkpoint.md` at the worktree root.
  - `hook_compact.py` — Claude Code `SessionStart` (`matcher: "compact"`) hook (~105 ms) that re-injects git status, `.bussola-scope`, `.bussola-checkpoint.md`, and `docs/WORKBOARD.md` after compaction.
  - `_bussola_scope.py` — single shared scope matcher used by both `hook_scope.py` and `check_scope.py`.
  - `test_bussola.py` — self-contained regression suite (`python3 skills/bussola/scripts/test_bussola.py`).

---

## Install

### Claude Code (Plugin Marketplace)
```text
/plugin marketplace add Psalmustrack/bussola
/plugin install bussola@bussola
```

### Universal Agent Skills CLI (Claude Code, Codex, Cursor, Gemini)
```bash
npx skills add Psalmustrack/bussola
```

### Manual Copy / Claude Desktop
- **CLI agents:** copy `skills/bussola/` into `~/.claude/skills/bussola`, `~/.codex/skills/bussola`, or `~/.gemini/skills/bussola`.
- **Claude Desktop:** download `bussola-skill.zip` from the [latest Release](https://github.com/Psalmustrack/bussola/releases/latest) (or zip `skills/bussola` so `bussola/SKILL.md` is at the top of the archive) and upload it in **Customize → Skills**.

---

## Quick Usage

Once installed, ask your agent:
> *"Apply Bussola to this repository. Start with Step 1 (read-only audit and plan) without editing any files."*

### Running the scripts directly
```bash
# Check live docs and module AGENTS.md coverage
python3 skills/bussola/scripts/check_doc.py --root . --modules-dir app --skip-module app/trivial

# Check branch scope before merging (coordinator always passes explicit --allow)
python3 skills/bussola/scripts/check_scope.py --base main --allow app/auth/ --allow tests/auth/ --check-drift

# Run the kit's own regression suite
python3 skills/bussola/scripts/test_bussola.py
```

### Enabling Claude Code hooks in a shared repository
1. Copy `skills/bussola/scripts/` into `scripts/bussola/` inside your repo.
2. Copy [`skills/bussola/templates/HOOKS-claude.json`](skills/bussola/templates/HOOKS-claude.json) into `.claude/settings.json`.
3. Add `.bussola-scope` and `.bussola-checkpoint.md` to your `.gitignore`.

*(Note: `hook_scope.py` guards `Write`/`Edit` tools, not `Bash` commands. Always run `check_scope.py --base <base> --allow <scope>` before merging.)*

---

## License

[MIT](LICENSE)
