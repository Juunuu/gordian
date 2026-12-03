"""Locate Cargo workspace roots without invoking Cargo or workspace code."""
import tomllib

from common import require

SHARED_ROOT = True
IGNORED = {'vendor','vendors','vendored','third_party','third-party'}


def inherits_workspace(doc):
    """Recognize Cargo inheritance only in manifest fields that support it."""
    def inherited(value):
        return isinstance(value, dict) and value.get('workspace') is True

    package = doc.get('package', {})
    fields = ('version', 'authors', 'description', 'documentation', 'readme',
              'homepage', 'repository', 'license', 'license-file', 'keywords',
              'categories', 'publish', 'edition', 'rust-version', 'exclude', 'include')
    if any(inherited(package.get(key)) for key in fields):
        return True
    if inherited(doc.get('lints')):
        return True
    # Dependency inheritance also occurs in target-specific dependency tables.
    for section in (doc, *doc.get('target', {}).values()):
        for key in ('dependencies', 'dev-dependencies', 'build-dependencies',
                    'dev_dependencies', 'build_dependencies'):
            if any(inherited(value) for value in section.get(key, {}).values()):
                return True
    return False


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
        excluded = enclosing is not None and any(
            p in {d.resolve() for d in enclosing.glob(pattern)}
            for pattern in manifests[enclosing]['workspace'].get('exclude',[]))
        if enclosing is None or excluded:
            # Workspace-inheriting manifests without an owner are detached
            # members. Retain their inputs but never invoke Cargo on them.
            if not inherits_workspace(doc):
                roots.add(p)
    inputs = [p for p in paths if p.suffix=='.rs' or p.name in ('Cargo.toml','Cargo.lock')
              or (p.parent.name=='.cargo' and p.name in ('config','config.toml'))]
    return sorted(roots),inputs
