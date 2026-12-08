"""Shared scope helpers for Bussola (`hook_scope.py` and `check_scope.py`).

Single source of truth for:
- `.bussola-scope` parsing (UTF-8 BOM-safe)
- path pattern matching (preserving leading dots like `.github/`, normalizing `./` and leading `/`)
- locating the enclosing worktree/scope root
"""

from __future__ import annotations

import fnmatch
from pathlib import Path

SCOPE_NAME = '.bussola-scope'
CHECKPOINT_NAME = '.bussola-checkpoint.md'


def normalize_pattern(pattern: str) -> str:
    """Strip leading `./` and `/`, preserving leading dots such as `.github/`."""
    pat = pattern.strip()
    while pat.startswith('./'):
        pat = pat[2:]
    pat = pat.lstrip('/')
    return pat


def matches(rel_path: str, pattern: str) -> bool:
    """Return True if `rel_path` (relative to repo/worktree root) matches `pattern`.

    Note: `*` crosses directory boundaries via `fnmatch` (`app/*.py` matches `app/sub/a.py`).
    Use a trailing slash (`app/api/`) to match a whole directory.
    """
    pat = normalize_pattern(pattern)
    if not pat:
        return False
    rel = rel_path.lstrip('/')
    if pat.endswith('/'):
        return rel.startswith(pat)
    if any(ch in pat for ch in ('*', '?', '[')):
        return fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch(rel, pat.rstrip('/') + '/*')
    return rel == pat or rel.startswith(pat + '/')


def load_patterns(scope_file: Path) -> list[str]:
    """Read patterns from `.bussola-scope` (one entry per line, `#` comments allowed, BOM-safe)."""
    if not scope_file.is_file():
        return []
    patterns: list[str] = []
    for raw in scope_file.read_text(encoding='utf-8-sig', errors='replace').splitlines():
        line = normalize_pattern(raw.split('#', 1)[0])
        if line:
            patterns.append(line)
    return patterns


def find_scope_root(start: Path) -> Path | None:
    """Walk upward from `start` until `.bussola-scope` is found; stop at the `.git` boundary."""
    cur = start if start.is_dir() else start.parent
    try:
        cur = cur.resolve()
    except OSError:
        return None
    for d in (cur, *cur.parents):
        if (d / SCOPE_NAME).is_file():
            return d
        if (d / '.git').exists():
            return None
    return None
