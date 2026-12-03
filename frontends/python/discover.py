"""Cheap eligibility probe; the Python producer owns semantic discovery."""
from frontends.python.project import EXCLUDED, SHEBANG


def discover(root, paths):
    inputs, found = [], False
    for p in paths:
        if any(d.startswith('.') or d in EXCLUDED for d in p.relative_to(root).parts[:-1]):
            continue
        if p.name in ('pyproject.toml','setup.cfg'):
            inputs.append(p)
        elif p.suffix in ('.py','.pyi'):
            inputs.append(p)
            found = True
        elif not p.suffix and not p.name.startswith('.'):
            with p.open('rb') as stream:
                if SHEBANG.match(stream.readline(512)):
                    inputs.append(p)
                    found = True
    return ([root],inputs) if found else ([],[])
