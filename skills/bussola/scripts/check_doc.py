#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Portable live-documentation linter (Bussola Method).

Zero external dependencies:
1. Checks Markdown links (inline and reference `[r]: path`) and backtick paths with `/` and a
   known file extension (even if the top-level directory was removed or is hidden like `.github/`)
   across live docs (`*.md` at repo root, module `AGENTS.md`, `docs/**/*.md`).
   - Supports paths relative to the card's directory (`doc.parent`), `%20` decoding, and root-relative `/docs/...` links.
   - Known bare filenames without a slash (`Dockerfile`, `Makefile`, `pyproject.toml`, etc.) emit a
     non-blocking warning so negative prose like "We do not use `Dockerfile`" never breaks CI.
   - Fenced code blocks (``` / ~~~) are intentionally skipped (warns if left unclosed).
   - Multi-word shell commands and bare non-root filenames (`routes.py`) are skipped to avoid false positives.
2. (Optional, `--modules-dir`) Checks that every code module has an `AGENTS.md` card, except modules
   explicitly exempted via `--skip-module <path>`.
3. (Optional, `--forbid-docs-modules`) Fails if a detached `docs/modules/` folder exists.
4. (Optional, `--warn-lines N`) Warns when a module `AGENTS.md` card exceeds N lines (non-blocking).

Usage:
    python3 check_doc.py --root . --modules-dir app --skip-module app/trivial --exclude docs/legal/
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import unquote

_IGNORED_DIRS = frozenset(
    {
        '.git',
        '.hg',
        '.svn',
        '.venv',
        'venv',
        'node_modules',
        '__pycache__',
        '.mypy_cache',
        '.pytest_cache',
        '.ruff_cache',
        '.claude',
    }
)
_ASSET_DIRS = frozenset({'static', 'templates', 'assets', 'public', 'dist', 'build'})
_ROOT_KNOWN_FILES = frozenset(
    {
        'Makefile',
        'Dockerfile',
        'docker-compose.yml',
        'compose.yml',
        'pyproject.toml',
        'package.json',
        'Cargo.toml',
        'go.mod',
        'requirements.txt',
        'AGENTS.md',
        'CLAUDE.md',
        'README.md',
        '.ignore',
        '.gitignore',
        '.dockerignore',
        '.pre-commit-config.yaml',
    }
)
_KNOWN_EXTS = frozenset(
    {
        '.py',
        '.md',
        '.txt',
        '.rst',
        '.html',
        '.htm',
        '.css',
        '.scss',
        '.js',
        '.mjs',
        '.cjs',
        '.ts',
        '.tsx',
        '.jsx',
        '.json',
        '.yml',
        '.yaml',
        '.toml',
        '.ini',
        '.cfg',
        '.conf',
        '.sh',
        '.bash',
        '.zsh',
        '.sql',
        '.go',
        '.rs',
        '.rb',
        '.java',
        '.kt',
        '.c',
        '.h',
        '.cpp',
        '.hpp',
        '.cs',
        '.php',
        '.vue',
        '.svelte',
        '.xml',
        '.csv',
        '.toon',
        '.env',
        '.example',
        '.lock',
    }
)
_DEFAULT_EXCLUDES = ('docs/history/', 'docs/archive/', 'docs/specs/', 'docs/storia/', 'docs/progetto/')
_MD_LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')
_REF_LINK = re.compile(r'^\s*\[[^\]]+\]:\s*<?([^>\s]+)>?')
_BACKTICK_TOKEN = re.compile(r'`([^\s`]+)`')
_SKIP_TOKENS = ('*', '<', '>', '…', '...', '{', '}', '$', '?', '://', '@')
_FENCE = re.compile(r'^\s*(`{3,}|~{3,})')


def _is_excluded(rel: str, excludes: tuple[str, ...]) -> bool:
    for ex in excludes:
        if ex.endswith('/'):
            if rel.startswith(ex):
                return True
        elif rel == ex:
            return True
    return False


def _discover_prefixes(root: Path) -> set[str]:
    return {
        p.name
        for p in sorted(root.iterdir())
        if p.is_dir() and not p.name.startswith('.') and p.name not in _IGNORED_DIRS
    }


def _live_docs(root: Path, excludes: tuple[str, ...]) -> list[Path]:
    found: set[Path] = set()
    for p in root.glob('*.md'):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not _is_excluded(rel, excludes):
            found.add(p)

    for p in root.rglob('AGENTS.md'):
        rel_parts = p.relative_to(root).parts
        if any(part in _IGNORED_DIRS or part.startswith('.') for part in rel_parts[:-1]):
            continue
        rel = p.relative_to(root).as_posix()
        if not _is_excluded(rel, excludes):
            found.add(p)

    docs_dir = root / 'docs'
    if docs_dir.is_dir():
        for p in docs_dir.rglob('*.md'):
            rel = p.relative_to(root).as_posix()
            if not _is_excluded(rel, excludes):
                found.add(p)

    return sorted(found)


def _clean_backtick_path(raw: str, prefixes: set[str]) -> str | None:
    cand = raw.rstrip('.,;:)')
    if not cand or cand.startswith(('-', '/', '~')):
        return None
    if any(tok in cand for tok in _SKIP_TOKENS):
        return None
    if ':' in cand:
        cand = cand.split(':', 1)[0]
    while cand.startswith('./'):
        cand = cand[2:]
    if not cand or cand.startswith(('-', '/', '~')) or any(tok in cand for tok in _SKIP_TOKENS):
        return None
    if '/' not in cand:
        return cand if cand in _ROOT_KNOWN_FILES else None
    top = cand.split('/', 1)[0]
    if cand.endswith('/'):
        return cand.rstrip('/') if top in prefixes else None
    last = cand.rsplit('/', 1)[-1]
    suffix = Path(last).suffix.lower()
    if top in prefixes and ('.' in last or last in _ROOT_KNOWN_FILES):
        return cand
    # Catch deleted top-level folders (`prototypes/demo.py`), dotfiles (`.github/workflows/ci.yml`),
    # and card-relative paths (`script/build.ts`)
    if suffix in _KNOWN_EXTS and not top.startswith('..'):
        return cand
    return None


def _path_exists(root: Path, doc: Path, cand: str, prefixes: set[str]) -> bool:
    if (root / cand).exists() or (doc.parent / cand).exists():
        return True
    if '/' not in cand and cand in _ROOT_KNOWN_FILES:
        return any((root / pref / cand).exists() for pref in prefixes)
    return False


def _check_link_target(root: Path, doc: Path, raw_target: str, prefixes: set[str]) -> bool:
    """Return True if a Markdown link target exists or should be ignored as an external/web route."""
    target = unquote(raw_target.split('#', 1)[0].split('?', 1)[0].strip())
    if not target or target.startswith(('http://', 'https://', 'mailto:', 'file://', 'tel:', 'javascript:')):
        return True
    if any(tok in target for tok in _SKIP_TOKENS):
        return True
    if target.startswith('/'):
        stripped = target.lstrip('/')
        if not stripped:
            return True
        if (root / stripped).exists():
            return True
        top = stripped.split('/', 1)[0]
        if Path(stripped).suffix.lower() not in _KNOWN_EXTS and top not in prefixes:
            return True
        return False
    resolved = (doc.parent / target).resolve()
    if resolved.exists():
        return True
    if not Path(target).suffix:
        if (doc.parent / f'{target}.md').exists() or (doc.parent / target / 'index.md').exists():
            return True
    return False


def check_paths(root: Path, excludes: tuple[str, ...]) -> tuple[list[str], list[str], list[str]]:
    """Return `(blocking_errors, bare_filename_warnings, unclosed_fence_warnings)`."""
    prefixes = _discover_prefixes(root)
    broken: list[str] = []
    root_warnings: list[str] = []
    fence_warnings: list[str] = []
    for doc in _live_docs(root, excludes):
        rel_doc = doc.relative_to(root).as_posix()
        fence_char: str | None = None
        fence_len = 0
        fence_open_line = 0
        for lineno, line in enumerate(
            doc.read_text(encoding='utf-8', errors='replace').splitlines(), start=1
        ):
            m_fence = _FENCE.match(line)
            if m_fence:
                marker = m_fence.group(1)
                if fence_char is None:
                    fence_char, fence_len, fence_open_line = marker[0], len(marker), lineno
                elif marker[0] == fence_char and len(marker) >= fence_len:
                    fence_char, fence_len, fence_open_line = None, 0, 0
                continue
            if fence_char is not None:
                continue

            for m in _MD_LINK.finditer(line):
                if not _check_link_target(root, doc, m.group(1), prefixes):
                    broken.append(f'{rel_doc}:{lineno} -> {m.group(1)}')

            m_ref = _REF_LINK.match(line)
            if m_ref and not _check_link_target(root, doc, m_ref.group(1), prefixes):
                broken.append(f'{rel_doc}:{lineno} -> {m_ref.group(1)}')

            for m in _BACKTICK_TOKEN.finditer(line):
                cand = _clean_backtick_path(m.group(1), prefixes)
                if cand is None:
                    continue
                if not _path_exists(root, doc, cand, prefixes):
                    if '/' not in cand and cand in _ROOT_KNOWN_FILES:
                        root_warnings.append(f'{rel_doc}:{lineno} -> `{cand}`')
                    else:
                        broken.append(f'{rel_doc}:{lineno} -> `{cand}`')

        if fence_char is not None:
            fence_warnings.append(f'{rel_doc}:{fence_open_line} (unclosed code fence)')

    return sorted(set(broken)), sorted(set(root_warnings)), sorted(set(fence_warnings))


def _norm_rel(path_str: str) -> str:
    p = path_str.strip()
    while p.startswith('./'):
        p = p[2:]
    return p.lstrip('/').rstrip('/')


def check_modules(
    root: Path, modules_dirs: list[str], skip_modules: set[str] | None = None
) -> list[str]:
    skipped = {_norm_rel(s) for s in (skip_modules or set()) if _norm_rel(s)}
    missing: list[str] = []
    for rel_dir in modules_dirs:
        base = root / rel_dir
        if not base.is_dir():
            missing.append(f'(missing directory: {rel_dir})')
            continue
        children = [
            c
            for c in sorted(base.iterdir())
            if c.is_dir() and not c.name.startswith(('_', '.')) and c.name not in _ASSET_DIRS
        ]
        is_python_pkg_root = any((c / '__init__.py').is_file() for c in children)
        for child in children:
            rel = child.relative_to(root).as_posix()
            if rel in skipped:
                continue
            if is_python_pkg_root:
                has_code = (child / '__init__.py').is_file()
            else:
                has_code = any(
                    next(child.glob(ext), None) is not None
                    for ext in ('*.py', '*.ts', '*.tsx', '*.js', '*.go', '*.rs', '*.rb')
                )
            if has_code and not (child / 'AGENTS.md').is_file():
                missing.append(rel)
    return missing


def warn_long_cards(root: Path, excludes: tuple[str, ...], max_lines: int) -> list[str]:
    warnings: list[str] = []
    for doc in _live_docs(root, excludes):
        if doc.name != 'AGENTS.md' or doc.parent == root:
            continue
        lines = len(doc.read_text(encoding='utf-8', errors='replace').splitlines())
        if lines > max_lines:
            warnings.append(f'{doc.relative_to(root).as_posix()}: {lines} lines (soft cap {max_lines})')
    return warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='Check live documentation paths and module AGENTS.md coverage.'
    )
    parser.add_argument('--root', default='.', help='Repository root directory (default: .)')
    parser.add_argument('--exclude', action='append', default=[], help='Prefix (with /) or file to exclude')
    parser.add_argument('--modules-dir', action='append', default=[], help='Directory whose modules require AGENTS.md')
    parser.add_argument(
        '--skip-module',
        action='append',
        default=[],
        help='Module explicitly exempted from requiring AGENTS.md (e.g. --skip-module app/trivial)',
    )
    parser.add_argument('--forbid-docs-modules', action='store_true', help='Fail if docs/modules/ exists')
    parser.add_argument(
        '--warn-lines', type=int, default=100, help='Warn if a module AGENTS.md exceeds N lines (0=off)'
    )
    opts = parser.parse_args(argv)

    root = Path(opts.root).resolve()
    excludes = _DEFAULT_EXCLUDES + tuple(opts.exclude)

    errors = False
    broken, root_warnings, fence_warnings = check_paths(root, excludes)
    if broken:
        errors = True
        print('Broken paths in live docs:', file=sys.stderr)
        for item in broken:
            print(f'  - {item}', file=sys.stderr)
    if root_warnings:
        print('WARNING (missing bare filenames — verify if prose/negative mention):')
        for item in root_warnings:
            print(f'  ~ {item}')
    if fence_warnings:
        print('WARNING (unclosed code fence — checking stopped before end of file):')
        for item in fence_warnings:
            print(f'  ~ {item}')

    if opts.modules_dir:
        missing = check_modules(root, opts.modules_dir, set(opts.skip_module))
        if missing:
            errors = True
            print('Modules missing AGENTS.md (add a card or exempt with --skip-module):', file=sys.stderr)
            for item in missing:
                print(f'  - {item}', file=sys.stderr)

    if opts.forbid_docs_modules and (root / 'docs' / 'modules').exists():
        errors = True
        print('docs/modules/ must not exist: move module cards to <module>/AGENTS.md.', file=sys.stderr)

    if opts.warn_lines > 0:
        for w in warn_long_cards(root, excludes, opts.warn_lines):
            print(f'WARNING (gardener): {w}')

    if errors:
        return 1
    print(f'Bussola doc check GREEN ({len(_live_docs(root, excludes))} live docs verified).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
