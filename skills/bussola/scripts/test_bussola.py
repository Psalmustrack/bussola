#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Self-contained regression suite for the Bussola script kit (zero dependencies).

Usage:
    python3 skills/bussola/scripts/test_bussola.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
TEMPLATES = SCRIPTS.parent / 'templates'


def _run(
    cmd: list[str] | str,
    *,
    cwd: Path | None = None,
    stdin: str | None = None,
    shell: bool = False,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        input=stdin,
        capture_output=True,
        text=True,
        shell=shell,
        env=env,
        check=False,
    )


def _git(repo: Path, *args: str) -> str:
    r = _run(['git', '-C', str(repo), *args])
    assert r.returncode == 0, f'git {args} failed: {r.stderr}'
    return r.stdout


def _init_repo(base: Path) -> Path:
    repo = base / 'repo'
    repo.mkdir(parents=True)
    _git(repo, 'init', '-b', 'main')
    _git(repo, 'config', 'user.email', 'test@example.com')
    _git(repo, 'config', 'user.name', 'Test')
    for d in ('app/allowed', 'app/forbidden', 'app/trivial', '.github/workflows', 'docs'):
        (repo / d).mkdir(parents=True)
    (repo / 'app/allowed/__init__.py').write_text('')
    (repo / 'app/allowed/AGENTS.md').write_text('# Allowed\n')
    (repo / 'app/allowed/ok.py').write_text('X = 1\n')
    (repo / 'app/forbidden/__init__.py').write_text('')
    (repo / 'app/forbidden/AGENTS.md').write_text('# Forbidden\n')
    (repo / 'app/forbidden/secret.py').write_text('SECRET = 1\n')
    (repo / 'app/trivial/__init__.py').write_text('')
    (repo / 'app/trivial/const.py').write_text('C = 1\n')
    (repo / '.github/workflows/ci.yml').write_text('name: ci\n')
    (repo / 'pyproject.toml').write_text('[project]\nname = "demo"\n')
    (repo / 'AGENTS.md').write_text('# Demo\nUses `pyproject.toml` and `app/allowed/ok.py`.\n')
    _git(repo, 'add', '.')
    _git(repo, 'commit', '-m', 'init')
    return repo


def test_rename_detection(tmp: Path) -> None:
    """git mv from forbidden -> allowed must fail both staged and committed."""
    repo = _init_repo(tmp / 't_rename')
    _git(repo, 'checkout', '-b', 'feat/move')
    _git(repo, 'mv', 'app/forbidden/secret.py', 'app/allowed/secret.py')
    r1 = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/'])
    assert r1.returncode == 1 and 'app/forbidden/secret.py' in r1.stderr

    _git(repo, 'commit', '-m', 'move')
    r2 = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/'])
    assert r2.returncode == 1 and 'app/forbidden/secret.py' in r2.stderr


def test_dot_prefix_bom_and_leading_slash(tmp: Path) -> None:
    """`.github/`, UTF-8 BOM, and leading `/app/allowed/` work identically across both scripts."""
    repo = _init_repo(tmp / 't_dot')
    _git(repo, 'checkout', '-b', 'feat/ci')
    (repo / '.bussola-scope').write_bytes('\ufeff.github/\n/app/allowed/\n'.encode('utf-8'))

    for target in (repo / '.github/workflows/ci.yml', repo / 'app/allowed/ok.py'):
        p = json.dumps({'tool_name': 'Edit', 'cwd': str(repo), 'tool_input': {'file_path': str(target)}})
        r = _run([sys.executable, str(SCRIPTS / 'hook_scope.py')], stdin=p)
        assert r.returncode == 0 and r.stdout.strip() == '', f'Wrongly denied {target}: {r.stdout}'

    (repo / '.github/workflows/ci.yml').write_text('name: ci-v2\n')
    rc = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', '/.github/'])
    assert rc.returncode == 0


def test_empty_or_comments_only_scope_is_fail_closed(tmp: Path) -> None:
    """An existing `.bussola-scope` with no valid paths must deny writes (fail-closed)."""
    repo = _init_repo(tmp / 't_empty_scope')
    (repo / '.bussola-scope').write_text('# comment only\n   \n')
    p = json.dumps({'tool_name': 'Write', 'cwd': str(repo), 'tool_input': {'file_path': str(repo / 'app/allowed/ok.py')}})
    r = _run([sys.executable, str(SCRIPTS / 'hook_scope.py')], stdin=p)
    assert json.loads(r.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny'


def test_root_session_writing_worktree(tmp: Path) -> None:
    """Session opened in repo root is blocked when editing out-of-scope files inside a worktree."""
    repo = _init_repo(tmp / 't_wt')
    wt = tmp / 't_wt/wt-batch'
    _git(repo, 'worktree', 'add', '-b', 'feat/wt', str(wt), 'main')
    (wt / '.bussola-scope').write_text('app/allowed/\n')

    p_bad = json.dumps({'tool_name': 'Write', 'cwd': str(repo), 'tool_input': {'file_path': str(wt / 'app/forbidden/newdir/x.py')}})
    r_bad = _run([sys.executable, str(SCRIPTS / 'hook_scope.py')], stdin=p_bad)
    assert json.loads(r_bad.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny'

    p_ok = json.dumps({'tool_name': 'Write', 'cwd': str(repo), 'tool_input': {'file_path': str(wt / 'app/allowed/newdir/ok.py')}})
    r_ok = _run([sys.executable, str(SCRIPTS / 'hook_scope.py')], stdin=p_ok)
    assert r_ok.returncode == 0 and r_ok.stdout.strip() == ''


def test_checkpoint_exact_exception_and_security(tmp: Path) -> None:
    """.bussola-checkpoint.md at worktree root is allowed; sibling .bussola-* or nested copies are denied."""
    repo = _init_repo(tmp / 't_ckpt')
    _git(repo, 'checkout', '-b', 'feat/ckpt')
    (repo / '.bussola-scope').write_text('app/allowed/\n')

    p_ckpt = json.dumps({'tool_name': 'Write', 'cwd': str(repo), 'tool_input': {'file_path': str(repo / '.bussola-checkpoint.md')}})
    r_ckpt = _run([sys.executable, str(SCRIPTS / 'hook_scope.py')], stdin=p_ckpt)
    assert r_ckpt.returncode == 0 and r_ckpt.stdout.strip() == ''

    (repo / '.bussola-checkpoint.md').write_text('# Turn checkpoint\n')
    rc = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/'])
    assert rc.returncode == 0

    outside = tmp / 't_ckpt/outside.txt'
    outside.write_text('x')
    link = repo / 'app/allowed/escape.txt'
    link.symlink_to(outside)

    for label, target in [
        ('self-scope', repo / '.bussola-scope'),
        ('other-dot-bussola', repo / '.bussola-other.md'),
        ('nested-checkpoint', repo / 'app/forbidden/.bussola-checkpoint.md'),
        ('traversal', repo / 'app/allowed/../forbidden/secret.py'),
        ('symlink', link),
    ]:
        p = json.dumps({'tool_name': 'Write', 'cwd': str(repo), 'tool_input': {'file_path': str(target)}})
        r = _run([sys.executable, str(SCRIPTS / 'hook_scope.py')], stdin=p)
        assert json.loads(r.stdout)['hookSpecificOutput']['permissionDecision'] == 'deny', f'{label} was not denied!'

    (repo / '.bussola-other.md').write_text('sneaky\n')
    rc2 = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/'])
    assert rc2.returncode == 1 and '.bussola-other.md' in rc2.stderr


def test_non_ascii_and_arrow_filenames(tmp: Path) -> None:
    """Non-ASCII paths (`docs/café.md`) and ` -> ` in filenames work cleanly via `git -z`."""
    repo = _init_repo(tmp / 't_acc')
    _git(repo, 'checkout', '-b', 'feat/special')
    (repo / 'docs/café.md').write_text('# Café\n')
    (repo / 'app/allowed/a -> b.py').write_text('Y = 1\n')

    r1 = _run([
        sys.executable, str(SCRIPTS / 'check_scope.py'),
        '--root', str(repo), '--base', 'main', '--allow', 'docs/café.md', '--allow', 'app/allowed/',
    ])
    assert r1.returncode == 0, f'Failed on untracked special paths: {r1.stderr}'

    _git(repo, 'add', '.')
    _git(repo, 'commit', '-m', 'add special names')
    r2 = _run([
        sys.executable, str(SCRIPTS / 'check_scope.py'),
        '--root', str(repo), '--base', 'main', '--allow', 'docs/café.md', '--allow', 'app/allowed/',
    ])
    assert r2.returncode == 0, f'Failed on committed special paths: {r2.stderr}'

    r3 = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/'])
    assert r3.returncode == 1 and 'docs/café.md' in r3.stderr


def test_bash_tamper_and_drift(tmp: Path) -> None:
    """Warns on local .bussola-scope, catches Bash tampering with --allow, and emits non-blocking drift warnings."""
    repo = _init_repo(tmp / 't_drift')
    _git(repo, 'checkout', '-b', 'feat/drift')
    (repo / '.bussola-scope').write_text('app/allowed/\napp/forbidden/\n')
    (repo / 'app/forbidden/secret.py').write_text('SECRET = 2\n')
    (repo / 'app/allowed/ok.py').write_text('X = 2\n')

    r_loc = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main'])
    assert 'NOTE: scope read from local .bussola-scope' in r_loc.stderr

    r_coord = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/', '--check-drift'])
    assert r_coord.returncode == 1 and 'app/forbidden/secret.py' in r_coord.stderr and 'DRIFT WARNING' in r_coord.stdout

    _git(repo, 'checkout', '--', 'app/forbidden/secret.py')
    r_drift = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/', '--check-drift'])
    assert r_drift.returncode == 0 and 'DRIFT WARNING' in r_drift.stdout

    (repo / 'app/allowed/AGENTS.md').write_text('# Allowed v2\n')
    r_clean = _run([sys.executable, str(SCRIPTS / 'check_scope.py'), '--root', str(repo), '--base', 'main', '--allow', 'app/allowed/', '--check-drift'])
    assert r_clean.returncode == 0 and 'DRIFT WARNING' not in r_clean.stdout


def test_check_doc_deleted_dirs_edge_cases_and_false_positives(tmp: Path) -> None:
    """Covers deleted top-level dirs, dotfiles, non-ASCII, ref links, unclosed fences, and card-relative paths."""
    repo = _init_repo(tmp / 't_doc')

    # Deleted top-level directory (`prototypes/demo.py`) must fail
    (repo / 'AGENTS.md').write_text('# Demo\nOld prototype lived at `prototypes/demo.py`.\n')
    r_d1 = _run([sys.executable, str(SCRIPTS / 'check_doc.py'), '--root', str(repo)])
    assert r_d1.returncode == 1 and 'prototypes/demo.py' in r_d1.stderr

    # Dotfiles, non-ASCII, `./`, root NOTE.md, reference links, unclosed code fence
    (repo / 'AGENTS.md').write_text(
        '# Demo\n'
        'Broken 1: `.github/workflows/missing.yml`\n'
        'Broken 2: `docs/café.md`\n'
        'Broken 3: `./app/allowed/missing.py`\n'
        'See [ref][r1].\n\n[r1]: docs/ref_missing.md\n'
    )
    (repo / 'NOTE.md').write_text('# Notes\nStale: `prototypes/v0.html`\n```python\n# never closed\n')
    r_d2 = _run([sys.executable, str(SCRIPTS / 'check_doc.py'), '--root', str(repo)])
    assert r_d2.returncode == 1
    for expected in ('.github/workflows/missing.yml', 'docs/café.md', 'app/allowed/missing.py', 'docs/ref_missing.md', 'prototypes/v0.html'):
        assert expected in r_d2.stderr, f'Missing {expected} in stderr:\n{r_d2.stderr}'
    assert 'unclosed code fence' in r_d2.stdout

    # Card-relative paths, `%20`, root-relative `/docs/...`, site route `/pricing`, negative prose -> all GREEN
    (repo / 'NOTE.md').unlink()
    (repo / 'docs/guide ok.md').write_text('# Guide\n')
    (repo / 'services/site/script').mkdir(parents=True)
    (repo / 'services/site/script/build.ts').write_text('export {};\n')
    (repo / 'services/site/AGENTS.md').write_text('# Site\nRun `script/build.ts`.\n')
    (repo / 'AGENTS.md').write_text(
        '# Demo\n'
        'We do not use `Dockerfile` here.\n'
        'See [guide](docs/guide%20ok.md), [root](/docs/guide%20ok.md), and [site](/pricing).\n'
        'Uses `.github/workflows/ci.yml`, `./app/allowed/ok.py`, and `~/.claude/settings.json`.\n'
    )
    r_d3 = _run([
        sys.executable, str(SCRIPTS / 'check_doc.py'),
        '--root', str(repo), '--modules-dir', 'app', '--skip-module', './app/trivial',
    ])
    assert r_d3.returncode == 0, f'False positive:\n{r_d3.stderr}'
    assert 'WARNING' in r_d3.stdout and '`Dockerfile`' in r_d3.stdout


def test_hooks_template_missing_script_exits_1() -> None:
    """Both commands in HOOKS-claude.json warn on stderr and exit 1 if the script is missing."""
    raw = (TEMPLATES / 'HOOKS-claude.json').read_text(encoding='utf-8')
    assert '/Users/' not in raw and '$CLAUDE_PROJECT_DIR' in raw
    data = json.loads(raw)
    cmds = [
        data['hooks']['PreToolUse'][0]['hooks'][0]['command'],
        data['hooks']['SessionStart'][0]['hooks'][0]['command'],
    ]
    env = dict(os.environ, CLAUDE_PROJECT_DIR='/tmp/nonexistent-bussola-project')
    for cmd in cmds:
        r = _run(cmd, shell=True, env=env)
        assert r.returncode == 1, f'Expected exit 1 on missing script, got {r.returncode}'
        assert 'BUSSOLA WARNING: missing' in r.stderr


def test_hook_compact_output(tmp: Path) -> None:
    """hook_compact.py reloads git state, scope, checkpoint, and WORKBOARD.md cleanly."""
    repo = _init_repo(tmp / 't_compact')
    (repo / '.bussola-scope').write_text('app/allowed/\n')
    (repo / '.bussola-checkpoint.md').write_text('Next step: run tests.\n')
    (repo / 'docs/WORKBOARD.md').write_text('# Workboard\nBranch main\n')
    r = _run([sys.executable, str(SCRIPTS / 'hook_compact.py')], stdin=json.dumps({'cwd': str(repo)}))
    assert r.returncode == 0
    for needle in ('BUSSOLA POST-COMPACT', 'app/allowed/', 'Next step: run tests.', '# Workboard'):
        assert needle in r.stdout


def main() -> int:
    tests = [
        test_rename_detection,
        test_dot_prefix_bom_and_leading_slash,
        test_empty_or_comments_only_scope_is_fail_closed,
        test_root_session_writing_worktree,
        test_checkpoint_exact_exception_and_security,
        test_non_ascii_and_arrow_filenames,
        test_bash_tamper_and_drift,
        test_check_doc_deleted_dirs_edge_cases_and_false_positives,
        test_hooks_template_missing_script_exits_1,
        test_hook_compact_output,
    ]
    with tempfile.TemporaryDirectory(prefix='bussola-test-') as td:
        tmp = Path(td)
        for fn in tests:
            if fn.__code__.co_argcount == 1:
                fn(tmp)
            else:
                fn()
            print(f'PASS {fn.__name__}')
    print(f'\nALL {len(tests)} BUSSOLA TESTS PASSED!')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
