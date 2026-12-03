"""Source role is not projection activity or entity ownership."""
from pathlib import PurePosixPath


def classify(file, contexts):
    roles={k:set(v) for k,v in file['roles'].items()}
    path=file['path']
    def add(role, basis): roles.setdefault(role,set()).add(basis)
    if not roles:
        p=PurePosixPath(path); parts=p.parts
        if 'tests' in parts[:-1]:
            add('integration-test' if p.parent.name=='tests' else 'test-support','path-probable')
        elif 'examples' in parts[:-1]: add('example','path-probable')
        elif 'benches' in parts[:-1]: add('benchmark','path-probable')
        elif 'src' in parts[:-1]: add('implementation','path-probable')
        else: add('unknown','insufficient-evidence')
    return {r:sorted(v) for r,v in sorted(roles.items())}
