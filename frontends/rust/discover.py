"""Locate Cargo workspace roots without invoking Cargo or workspace code."""
from pathlib import Path
import tomllib

from common import require

SHARED_ROOT = True
IGNORED = {'vendor','vendors','vendored','third_party','third-party'}


def discover(root, paths):
    paths = [p for p in paths if not any(d in IGNORED for d in p.relative_to(root).parts[:-1])]
    manifests = {p.parent:tomllib.loads(p.read_text(encoding='utf-8'))
                 for p in paths if p.name=='Cargo.toml'}
    if not manifests:
        return [],[]
    workspaces = {p for p,doc in manifests.items() if 'workspace' in doc}
    roots = set(workspaces)
    for p, doc in sorted(manifests.items()):
        if p in workspaces:
            continue
        package = doc.get('package')
        require(isinstance(package,dict), 'Invalid Cargo manifest: '+str(p/'Cargo.toml'))
        explicit = package.get('workspace')
        if explicit is not None:
            owner = (p/explicit).resolve()
            require(owner in workspaces, 'Cargo workspace outside discovered repository: '+str(p))
            continue
        # Cargo infers the nearest enclosing workspace. Excluded projects are
        # standalone; Cargo itself checks actual member and path-dependency rules.
        enclosing = next((q for q in p.parents if q in workspaces),None)
        if enclosing is None:
            roots.add(p)
        else:
            excluded = {d.resolve() for pattern in manifests[enclosing]['workspace'].get('exclude',[])
                        for d in enclosing.glob(pattern)}
            if p in excluded:
                roots.add(p)
    inputs = [p for p in paths if p.suffix=='.rs' or p.name in ('Cargo.toml','Cargo.lock')
              or (p.parent.name=='.cargo' and p.name in ('config','config.toml'))]
    return sorted(roots),inputs
