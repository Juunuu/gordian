"""Source role is not projection activity or entity ownership."""
from pathlib import PurePosixPath


def target_role(file, context):
    """Membership in a captured Cargo target, not ownership of individual entities."""
    if not context or context['id'] not in file['active_contexts'] or not context.get('member'): return None
    kinds=set(context.get('target_kind',[])); root=context.get('root')==file['path']
    if 'test' in kinds: return 'integration-test' if root else 'test-support'
    if 'example' in kinds: return 'example'
    if 'bench' in kinds: return 'benchmark'
    if 'custom-build' in kinds: return 'build-script'
    if kinds: return 'implementation'
    return None


def classify(file, contexts):
    roles={}
    path=file['path']
    def add(role, basis): roles.setdefault(role,set()).add(basis)
    for i in file['active_contexts']:
        role=target_role(file,contexts[i])
        if role: add(role,'captured-target')
    if not roles:
        p=PurePosixPath(path); parts=p.parts
        if 'tests' in parts[:-1]:
            add('integration-test' if p.parent.name=='tests' else 'test-support','path-probable')
        elif 'examples' in parts[:-1]: add('example','path-probable')
        elif 'benches' in parts[:-1]: add('benchmark','path-probable')
        elif p.name=='build.rs': add('build-script','path-probable')
        elif 'src' in parts[:-1]: add('implementation','path-probable')
        else: add('unknown','insufficient-evidence')
    return {r:sorted(v) for r,v in sorted(roles.items())}
