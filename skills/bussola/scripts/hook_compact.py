#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Claude Code SessionStart (`matcher: "compact"`) hook — reloads Bussola state after compaction.

Prints a compact context bundle (~4–7 KB max, cut only on line boundaries) to `stdout` so Claude Code
re-injects it right after context compaction:
1. Current worktree/branch, `git status -s` (max 15 lines), and last 3 commits.
2. Active write scope (`.bussola-scope`), if present.
3. Turn scratchpad (`.bussola-checkpoint.md`), if present (2,000-char cap).
4. Live workboard (`docs/WORKBOARD.md`, falling back to `docs/CANTIERE.md`), if present (4,500-char cap).
5. Three-line guardrail reminder: code is truth · run fast check · max-3-attempts circuit breaker.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _bussola_scope as scope  # noqa: E402

_MAX_CHECKPOINT_CHARS = 2000
_MAX_WORKBOARD_CHARS = 4500
_WORKBOARD_CANDIDATES = ('docs/WORKBOARD.md', 'docs/CANTIERE.md')


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ['git', '-c', 'core.quotePath=false', '-C', str(cwd), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout.strip() if res.returncode == 0 else ''


def _read_capped(path: Path, limit: int) -> str:
    txt = path.read_text(encoding='utf-8', errors='replace').strip()
    if len(txt) <= limit:
        return txt
    cut = txt[:limit]
    if '\n' in cut:
        cut = cut.rsplit('\n', 1)[0]
    return cut.rstrip() + '\n… [truncated: read full file if needed]'


def build_context(cwd: Path) -> str:
    root_str = _git(cwd, 'rev-parse', '--show-toplevel')
    root = Path(root_str) if root_str else cwd.resolve()

    branch = _git(root, 'rev-parse', '--abbrev-ref', 'HEAD') or '(non-git)'
    status_lines = [l for l in _git(root, 'status', '-s').splitlines() if l.strip()]
    recent_log = _git(root, 'log', '-n', '3', '--oneline')

    parts: list[str] = [
        '=== BUSSOLA POST-COMPACT (state reloaded from disk) ===',
        f'Directory: {root} | Branch: {branch}',
    ]

    if status_lines:
        shown = '\n'.join('  ' + l for l in status_lines[:15])
        extra = f'\n  … (+{len(status_lines) - 15} more)' if len(status_lines) > 15 else ''
        parts.append(f'Modified files:\n{shown}{extra}')
    else:
        parts.append('Modified files: none (clean working tree)')

    if recent_log:
        parts.append('Recent commits:\n' + '\n'.join('  ' + l for l in recent_log.splitlines()))

    patterns = scope.load_patterns(root / scope.SCOPE_NAME)
    if patterns:
        parts.append(f'Active write scope ({scope.SCOPE_NAME}): ' + ', '.join(patterns))

    ckpt = root / scope.CHECKPOINT_NAME
    if ckpt.is_file():
        parts.append(f'--- {scope.CHECKPOINT_NAME} ---\n' + _read_capped(ckpt, _MAX_CHECKPOINT_CHARS))

    for rel_wb in _WORKBOARD_CANDIDATES:
        wb = root / rel_wb
        if wb.is_file():
            parts.append(f'--- {rel_wb} ---\n' + _read_capped(wb, _MAX_WORKBOARD_CHARS))
            break

    parts.append(
        'Fixed reminders:\n'
        '1. The Compass orients, the code is truth on constants, status codes, and field names.\n'
        '2. Before finishing: run the project fast check (linter + targeted tests + scope check).\n'
        '3. Anti-loop circuit breaker: max 3 attempts on any error/failing test, then stop with BLOCKED.'
    )
    return '\n\n'.join(parts) + '\n'


def main() -> int:
    cwd_str = os.getcwd()
    if not sys.stdin.isatty():
        try:
            data = json.load(sys.stdin)
            if isinstance(data, dict) and data.get('cwd'):
                cwd_str = str(data['cwd'])
        except Exception:
            pass
    print(build_context(Path(cwd_str)), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
