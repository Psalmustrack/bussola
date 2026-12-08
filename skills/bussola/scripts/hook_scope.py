#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Claude Code PreToolUse hook — blocks `Write`/`Edit` outside `.bussola-scope` in real time.

Zero external dependencies, zero subprocesses (~25 ms):
- Searches for `.bussola-scope` from both `cwd` and the target file's parent directory
  (catching sessions opened in the main checkout that edit files inside a scoped worktree).
- If no `.bussola-scope` exists, allows everything (exit 0).
- If `.bussola-scope` exists but is empty or comments-only, DENIES (fail-closed).
- Always blocks: edits to `.bussola-scope`, path traversal / symlink escapes, and out-of-scope files.
- Always allows: the exact `.bussola-checkpoint.md` scratchpad at the worktree root.
- Known boundary: protects `Write`/`Edit`/`MultiEdit`/`NotebookEdit`, not `Bash` commands or
  external MCP file-writing tools. Final gate remains `check_scope.py --base <base> --allow <scope>`.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bussola_scope as scope  # noqa: E402

_WRITE_TOOLS = frozenset({'Write', 'Edit', 'MultiEdit', 'NotebookEdit'})


def _deny(reason: str) -> int:
    payload = {
        'hookSpecificOutput': {
            'hookEventName': 'PreToolUse',
            'permissionDecision': 'deny',
            'permissionDecisionReason': reason,
        }
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0

    if data.get('tool_name', '') not in _WRITE_TOOLS:
        return 0

    tool_input = data.get('tool_input') or {}
    raw_target = (
        tool_input.get('file_path') or tool_input.get('notebook_path') or tool_input.get('path')
    )
    if not raw_target or not isinstance(raw_target, str):
        return 0

    cwd = Path(data.get('cwd') or os.getcwd())
    target_path = Path(raw_target)
    if not target_path.is_absolute():
        target_path = cwd / target_path
    resolved = target_path.resolve()

    root = scope.find_scope_root(cwd) or scope.find_scope_root(resolved.parent)
    if root is None:
        return 0

    patterns = scope.load_patterns(root / scope.SCOPE_NAME)
    if not patterns:
        return _deny(
            f"'{scope.SCOPE_NAME}' exists in '{root}' but is empty or comments-only: "
            'writes denied (fail-closed; ask the coordinator for a valid one-per-line scope).'
        )

    try:
        rel = resolved.relative_to(root).as_posix()
    except ValueError:
        return _deny(
            f"Bussola scope violation: '{raw_target}' resolves outside worktree '{root}'. "
            f'Stay within paths allowed by {scope.SCOPE_NAME}: {patterns}.'
        )

    if rel == scope.SCOPE_NAME:
        return _deny(
            f"Editing '{scope.SCOPE_NAME}' is forbidden: only the coordinator may change the task scope."
        )

    # Exact exception only for the anti-compaction checkpoint file at the worktree root
    if rel == scope.CHECKPOINT_NAME:
        return 0

    if any(scope.matches(rel, pat) for pat in patterns):
        return 0

    return _deny(
        f"Bussola scope violation: '{rel}' is outside {scope.SCOPE_NAME} ({patterns}). "
        'Do not edit out-of-scope files; if a shared file is needed, stop and ask the coordinator.'
    )


if __name__ == '__main__':
    raise SystemExit(main())
