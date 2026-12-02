#!/usr/bin/env python3
"""Optional standard-library snapshot and initial checklist; no workflow engine."""
import argparse
import csv
import datetime
import json
import os
from pathlib import Path
import shutil
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXCLUDES = {'.git', 'target', 'build', 'out', '.gradle', '.idea', 'node_modules', '__pycache__', '.modernization', '.modernization-lite', '.pytest_cache'}
RESERVED_EXCLUDES = {'.git', '.modernization', '.modernization-lite'}
REWRITE_EXCLUSIONS = ('.modernization', '.modernization/**', '**/.modernization', '**/.modernization/**', '.modernization-lite', '.modernization-lite/**', '**/.modernization-lite', '**/.modernization-lite/**', '**/target/**')
POLICIES = [
    ('RUNTIME-JAVA-PARAMETERIZED', 'java-policy', 'Preserve or explicitly approved Java version'),
    ('SYSTEM-MARIADB-JDBC-SECURITY', 'dependency-security', 'Resolved MariaDB JDBC security floor and exclusion'),
    ('SYSTEM-SERVER-SELECTION', 'web-container', 'Selected Undertow replacement and configuration behavior'),
]
FIELDS = ['rule_id', 'family', 'title', 'status', 'scope', 'evidence', 'baseline_test', 'target_test', 'change', 'notes']


def within(path, root):
    return path == root or root in path.parents


def is_link(p):
    if p.is_symlink():
        return True
    # Windows junctions/reparse points must never be recursively followed.
    if hasattr(os.path, 'isjunction') and os.path.isjunction(p):
        return True
    return bool(getattr(p.lstat(), 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))


def write_checklist(path):
    with (ROOT / 'references/catalog.json').open(encoding='utf-8') as f:
        rules = json.load(f)['rules']
    with path.open('x', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for rid, family, title in [(r['id'], r['family'], r['title']) for r in rules] + POLICIES:
            w.writerow(dict(rule_id=rid, family=family, title=title, status='PENDING'))


def prepare_output(project, output):
    # Check lexical paths before resolving: the reserved tree must not redirect writes.
    reserved = project / '.modernization' / 'lite'
    base = Path(os.path.abspath(Path(output).expanduser())) if output else reserved
    if within(base, project):
        if not within(base, reserved):
            raise ValueError('Internal output must be under .modernization/lite/.')
        for part in reversed([base, *base.parents]):
            if part == project or not within(part, project):
                continue
            if (part.exists() or part.is_symlink()) and (is_link(part) or not part.is_dir()):
                raise ValueError(f'Reserved output path must be a real directory: {part}')
        base.mkdir(parents=True, exist_ok=True)
        if base.resolve() != base:
            raise ValueError('Reserved output must not redirect outside its intended path.')
        # Ignore only Lite-generated files; never modify the project or Full skill ignore file.
        ignore = reserved / '.gitignore'
        warnings = []
        if ignore.is_symlink() or (ignore.exists() and (is_link(ignore) or not ignore.is_file())):
            warnings.append('Existing Lite .gitignore is not a regular file; verify local Git exclusion manually.')
        else:
            try:
                with ignore.open('x', encoding='utf-8') as f:
                    f.write('# Local Lite migration artifacts; do not commit.\n*\n')
            except FileExistsError:
                try:
                    if '*' not in ignore.read_text(encoding='utf-8').splitlines():
                        warnings.append('Existing Lite .gitignore preserved; verify Git exclusion manually.')
                except (OSError, UnicodeError) as e:
                    warnings.append(f'Existing Lite .gitignore preserved; could not inspect: {e}')
            except OSError as e:
                warnings.append(f'Could not create local Git exclusion: {e}')
        return base, warnings
    resolved = base.resolve()
    if within(resolved, project):
        raise ValueError('External output must not resolve back into the project.')
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved, []


def snapshot(project, output=None, keep=(), extra=()):
    project = Path(project).expanduser().resolve(strict=True)
    if not project.is_dir() or not (project / 'pom.xml').is_file():
        raise ValueError('Select the Maven reactor directory containing pom.xml.')
    base, warnings = prepare_output(project, output)
    # Fresh exclusive directory, collision safe, no deletion or overwrite.
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    for i in range(10000):
        run = base / (stamp if i == 0 else f'{stamp}-{i:03}')
        try:
            run.mkdir(mode=0o700)
            break
        except FileExistsError:
            continue
    else:
        raise OSError('No unused run directory available.')
    baseline = run / 'baseline'
    baseline.mkdir()
    excludes = (DEFAULT_EXCLUDES | set(extra)) - set(keep)
    excludes.update(RESERVED_EXCLUDES)
    # Conventional build-output names only count at a Maven module root, not e.g. a Java package named target.
    module_outputs = {'target', 'build', 'out'} - set(extra)
    info = dict(project=str(project), run=str(run), baseline=str(baseline), checklist=str(run/'checks.csv'), excluded_directory_names=sorted(excludes), excluded=[], omitted=[], copied_files=0, copied_links=0, status='IN_PROGRESS', warnings=warnings, rewrite_exclusions=list(REWRITE_EXCLUSIONS))
    links = []

    def omit(p, reason):
        info['omitted'].append({'path': str(p.relative_to(project)), 'reason': str(reason)})

    def copy_dir(src, dst):
        try:
            entries = sorted(src.iterdir(), key=lambda p: p.name)
        except OSError as e:
            omit(src, e)
            return
        for p in entries:
            q = dst / p.name
            try:
                # .git can be a file for Git worktrees. Other excluded names are directory-only.
                if p.name.casefold() in RESERVED_EXCLUDES or (p.name in excludes and (p.name not in module_outputs or (src / 'pom.xml').is_file()) and (is_link(p) or p.is_dir())):
                    info['excluded'].append(str(p.relative_to(project)))
                elif is_link(p):
                    links.append((p, q))
                elif p.is_dir():
                    q.mkdir()
                    copy_dir(p, q)
                elif p.is_file() and stat.S_ISREG(p.stat().st_mode):
                    shutil.copy2(p, q)
                    info['copied_files'] += 1
                else:
                    omit(p, 'special file; not copied')
            except OSError as e:
                omit(p, e)

    copy_dir(project, baseline)
    for p, q in links:
        try:
            target = p.resolve(strict=True)
            if not within(target, project):
                omit(p, 'external link; not followed')
                continue
            relative_target = target.relative_to(project)
            if any(part.casefold() in RESERVED_EXCLUDES for part in relative_target.parts):
                omit(p, 'link points into reserved migration or Git artifacts; not copied')
                continue
            mapped = baseline / relative_target
            if not mapped.exists():
                omit(p, 'link target was not copied (excluded or unavailable)')
                continue
            # Never retain an absolute path into live source. Directory cycles are omitted.
            if target.is_dir() and within(p.parent.resolve(), target):
                omit(p, 'cyclic directory link; not copied')
                continue
            q.symlink_to(os.path.relpath(mapped, q.parent), target_is_directory=target.is_dir())
            info['copied_links'] += 1
        except (OSError, RuntimeError, NotImplementedError) as e:
            omit(p, e)
    info['status'] = 'COMPLETE_WITH_OMISSIONS' if info['omitted'] else 'COMPLETE'
    write_checklist(run / 'checks.csv')
    (run / 'progress.md').write_text('# Migration progress\n\n- Intent / profiles / Java / server: PENDING\n- Source dependency tree / recipe plan: PENDING\n- Snapshot: ' + info['status'] + '\n- Rewrite / Agent upgrade: PENDING\n- Build and tests: PENDING\n- Custom review and focused A/B: PENDING\n- Final report: PENDING\n', encoding='utf-8')
    (run / 'snapshot.json').write_text(json.dumps(info, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest='cmd', required=True)
    s = subs.add_parser('snapshot', help='Copy reactor and initialize a new checklist')
    s.add_argument('--project', required=True)
    s.add_argument('--output', help='Optional parent of fresh run directory under .modernization/lite or outside reactor')
    s.add_argument('--keep-dir', action='append', default=[])
    s.add_argument('--exclude-dir', action='append', default=[])
    subs.add_parser('rewrite-exclusions', help='Print required OpenRewrite exclusion argument')
    args = p.parse_args()
    if args.cmd == 'rewrite-exclusions':
        print('-Drewrite.exclusions=' + ','.join(REWRITE_EXCLUSIONS))
        return 0
    try:
        result = snapshot(args.project, args.output, args.keep_dir, args.exclude_dir)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0 if result['status'] == 'COMPLETE' else 2
    except (OSError, ValueError, RuntimeError) as e:
        print(f'Snapshot error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
