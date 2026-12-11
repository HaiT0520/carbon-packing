"""Check the staged snapshot without running services or changing files."""
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 45 * 1024 * 1024
TEXT = {'.md', '.py', '.ps1', '.json', '.html', '.txt', '.jinja'}
PATTERNS = {
    'GitHub token': rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})',
    'API key': rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}',
    'private key': rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
    'literal bearer': rb'(?i)Bearer\s+[A-Za-z0-9_-]{20,}',
}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    entries = git('ls-files', '--stage', '-z').split(b'\0')
    tracked = {}
    for entry in filter(None, entries):
        meta, name = entry.split(b'\t', 1)
        mode, sha, stage = meta.split()
        name = name.decode('utf-8')
        if stage != b'0':
            raise SystemExit('Unresolved conflict: ' + name)
        tracked[name] = (mode, sha.decode())
    if not tracked:
        raise SystemExit('No staged files. Explicitly git add the intended files first.')
    errors = []
    total = 0
    for name, (mode, sha) in tracked.items():
        if mode not in (b'100644', b'100755'):
            errors.append(f'{name}: unexpected mode {mode.decode()}')
            continue
        data = git('cat-file', 'blob', sha)
        total += len(data)
        if len(data) > MAX_BYTES:
            errors.append(f'{name}: exceeds repository 45 MiB limit')
        if any(s in name for s in ('接入卡', '群聊', '.env', '__pycache__')):
            errors.append(f'{name}: local-only material')
        if data.startswith(b'version https://git-lfs.github.com/spec/v1'):
            errors.append(f'{name}: unresolved Git LFS pointer')
        if Path(name).suffix in TEXT:
            for label, pattern in PATTERNS.items():
                if re.search(pattern, data):
                    errors.append(f'{name}: possible {label}; inspect locally')
        if Path(name).suffix == '.md' and not name.startswith('PhysBrain/'):
            content = data.decode('utf-8-sig')
            for target in re.findall(r'\]\(([^)]+)\)', content):
                target = target.strip('<>')
                parts = urlsplit(target)
                if parts.scheme or not parts.path:
                    continue
                resolved = (ROOT / name).parent / unquote(parts.path)
                try:
                    rel = resolved.resolve().relative_to(ROOT).as_posix()
                except ValueError:
                    errors.append(f'{name}: link outside repository: {target}')
                    continue
                if rel not in tracked and not any(p.startswith(rel + '/') for p in tracked):
                    errors.append(f'{name}: link absent from staged snapshot: {target}')
    if errors:
        print('\n'.join(errors))
        return 1
    print(f'PASS: {len(tracked)} staged files, {total / 1024 / 1024:.2f} MiB; '
          'size, common credentials, LFS pointers and local Markdown links checked.')
    print('Binary document contents and unrecognized secret formats need manual review.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
