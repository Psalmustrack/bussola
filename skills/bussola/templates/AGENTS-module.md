# <module> (`<path/to/module/>`)

> **Status:** live · **Global rules:** [AGENTS.md](../../AGENTS.md) · **Code map:** [CODE-MAP.md](../../docs/CODE-MAP.md)
> *(For Claude Code, add a one-line `CLAUDE.md` next to this file: `@AGENTS.md`.)*

## Purpose

In 2–4 lines: what this module owns, who calls it, and where its boundary ends.
*(Do not list files, function signatures, or routes here: those live in code and the generated map.)*

## Invisible Rules

Only what is not obvious from reading the code (required check ordering, locks, transactions, security invariants, intentional exceptions):
- **<Rule 1>:** …
- **<Rule 2>:** …

## Current Traps and Limits

Real bugs already hit or known constraints not to break (delete as soon as fixed):
- **<Trap 1>:** …

## How to Test

```bash
<exact command to run this module's tests>
```
