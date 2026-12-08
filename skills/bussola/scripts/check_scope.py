#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Mechanical file-scope and doc-drift checker for a branch or worktree (Bussola Method).

Inspects all touched files via NUL-terminated (`-z`) `git` output (committed diff against `--base`
using `--no-renames -z` so both source and destination of every `git mv` are checked, plus
working-tree, staged, and untracked files — immune to non-ASCII paths, spaces, and ` -> ` in filenames).

IMPORTANT: before merging, the coordinator must always pass explicit `--allow` flags taken
from the task brief (never rely solely on `.bussola-scope` inside the worktree, which a Bash
command could modify).

Usage:
    python3 check_scope.py --base dev/main --allow app/auth/ --allow tests/auth*
    python3 check_scope.py --base main --allow app/api/ --shared app/models.py --check-drift
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bussola_scope as scope  # noqa: E402

_CODE_EXTS = frozenset({'.py', '.ts', '.tsx', '.js', '.jsx', '.go', '.rs', '.rb', '.java', '.kt'})
_CARD_NAMES = ('AGENTS.md', 'CLAUDE.md')
# Only the two exact control files at the worktree root (never broad `.bussola-*` prefixes)
_META_FILES = frozenset({scope.SCOPE_NAME, scope.CHECKPOINT_NAME})


def _git(root: Path, *args: str) -> str:
    res = subprocess.run(
        ['git', '-c', 'core.quotePath=false', '-C', str(root), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {res.stderr.strip()}")
    return res.stdout


def changed_files(root: Path, base: str) -> list[str]:
    """Return all files touched relative to `base`, including both sides of any rename."""
    files: set[str] = set()
    diff_raw = _git(root, 'diff', '--name-only', '--no-renames', '-z', f'{base}...HEAD')
    for entry in diff_raw.split('\0'):
        if entry and entry not in _META_FILES:
            files.add(entry)

    # With `-z`, git emits `XY <new>\0<orig>\0` for R/C entries and never quotes or uses ` -> `.
    status_raw = _git(root, 'status', '--porcelain', '-z', '-uall')
    parts = status_raw.split('\0')
    i = 0
    while i < len(parts):
        rec = parts[i]
        i += 1
        if len(rec) < 4:
            continue
        xy = rec[:2]
        path = rec[3:]
        if path and path not in _META_FILES:
            files.add(path)
        if 'R' in xy or 'C' in xy:
            if i < len(parts):
                orig = parts[i]
                i += 1
                if orig and orig not in _META_FILES:
                    files.add(orig)

    return sorted(files)


def check_drift(root: Path, touched: list[str]) -> list[str]:
    """Non-blocking warning: modules whose code changed without updating their AGENTS.md card."""
    touched_set = set(touched)
    warnings: set[str] = set()
    for rel in touched:
        p = root / rel
        if p.suffix not in _CODE_EXTS:
            continue
        cur = p.parent
        while cur != root and root in cur.parents:
            cards = [cur / name for name in _CARD_NAMES if (cur / name).is_file()]
            if cards:
                card_rels = [c.relative_to(root).as_posix() for c in cards]
                if not any(cr in touched_set for cr in card_rels):
                    warnings.add(f"{cur.relative_to(root).as_posix()}/ ({', '.join(card_rels)})")
                break
            cur = cur.parent
    return sorted(warnings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Verify branch write scope (including renames) and optional module card drift.'
    )
    parser.add_argument('--root', default='.', help='Repository or worktree root (default: .)')
    parser.add_argument('--base', default='main', help='Base branch/commit for diff (default: main)')
    parser.add_argument(
        '--allow',
        action='append',
        default=[],
        help='Allowed prefix, file, or glob (repeatable; required for safe merge verification)',
    )
    parser.add_argument(
        '--shared',
        action='append',
        default=[],
        help='Shared files to always flag when touched (repeatable)',
    )
    parser.add_argument(
        '--check-drift',
        action='store_true',
        help='Warn (non-blocking) if module code changes without touching its AGENTS.md card',
    )
    opts = parser.parse_args(argv)

    root = Path(opts.root).resolve()
    from_file = False
    allowed = list(opts.allow)
    if not allowed:
        allowed = scope.load_patterns(root / scope.SCOPE_NAME)
        from_file = bool(allowed)
    if not allowed:
        print(
            f'No valid scope provided: pass at least one --allow flag or put at least one path in {scope.SCOPE_NAME}.',
            file=sys.stderr,
        )
        return 2

    if from_file:
        print(
            f'NOTE: scope read from local {scope.SCOPE_NAME}. '
            'Before merging, the coordinator must pass explicit --allow flags from the task brief.',
            file=sys.stderr,
        )

    try:
        touched = changed_files(root, opts.base)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if not touched:
        print(f'Scope GREEN (no files modified relative to {opts.base}).')
        return 0

    outside = [f for f in touched if not any(scope.matches(f, pat) for pat in allowed)]
    shared_hit = [f for f in touched if any(scope.matches(f, pat) for pat in opts.shared)]

    if shared_hit:
        print('WARNING — shared files touched (requires coordinator approval + full suite):', file=sys.stderr)
        for f in shared_hit:
            print(f'  ! {f}', file=sys.stderr)

    if opts.check_drift:
        drift = check_drift(root, touched)
        if drift:
            print('DRIFT WARNING (non-blocking) — code changed without updating its module card:')
            for d in drift:
                print(f'  ~ {d}')

    if outside:
        print(f'Scope VIOLATED ({len(outside)}/{len(touched)} files outside {allowed}):', file=sys.stderr)
        for f in outside:
            print(f'  - {f}', file=sys.stderr)
        return 1

    print(f'Scope GREEN ({len(touched)} touched files, all within scope relative to {opts.base}).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
