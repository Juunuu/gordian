"""Discover and run trusted semantic frontends; publish one verified bundle."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

from common import require
from compose import compose_bundles
from snapshot import load_bundle, verify_snapshot, write_json

HERE = Path(__file__).resolve().parent
# This is only a discovery walk; actual source ownership, exclusions, semantic
# configurations and input verification remain the producer's responsibility.
IGNORED = {'.git','.build','.obsidian','.venv','.cache','.next','.nuxt','.turbo',
           'node_modules','target','__pycache__','site-packages','dist-packages',
           'venv','virtualenv'}


def inventory(root):
    result = []
    for base, dirs, files in os.walk(root, followlinks=False):
        base = Path(base)
        dirs[:] = sorted(d for d in dirs if d not in IGNORED
                         and not (base/d).is_symlink()
                         and not (base/d/'pyvenv.cfg').is_file())
        result.extend(p for name in sorted(files) if not (p:=base/name).is_symlink()
                      and p.is_file())
    return tuple(sorted(result))


def hash_file(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def discover(root, installed=None):
    """Discovery plugins return semantic roots and conservative input paths.

    They run only trusted installed code and must not execute workspace code.
    No language-specific project rules live here.
    """
    if installed is None:
        installed = HERE/'frontends'
    paths = inventory(root)
    plan, inputs = [], set()
    for entry in sorted(Path(installed).glob('*/discover.py')):
        name = entry.parent.name
        executable = entry.with_name('extract.py')
        require(executable.is_file(), 'Missing frontend executable: '+name)
        hook = runpy.run_path(str(entry))
        roots, candidates = hook['discover'](root, paths)
        for scope in sorted(set(roots)):
            require(scope.is_dir() and scope.is_relative_to(root), 'Invalid discovered project root')
            plan.append((name, scope, executable, bool(hook.get('SHARED_ROOT',False))))
        for path in candidates:
            require(path.is_file() and path.is_relative_to(root), 'Invalid discovery input')
            inputs.add(path)
    return plan, {p.relative_to(root).as_posix():hash_file(p) for p in sorted(inputs)}


def explicit_frontend(name):
    frontend = Path(name).expanduser()
    if not frontend.is_file():
        require(name.isidentifier(), 'Invalid frontend name or executable path')
        frontend = HERE/'frontends'/name/'extract.py'
    require(frontend.is_file(), 'Frontend unavailable: '+name)
    return frontend.resolve()


def invoke(frontend, scope, output, options):
    command = [sys.executable,str(frontend)] if frontend.suffix == '.py' else [str(frontend)]
    subprocess.run([*command,str(scope),'--output',str(output),*options],check=True)


def frontend_options(values):
    result = {}
    for value in values:
        name, sep, arg = value.partition('=')
        require(sep and name.isidentifier() and bool(arg), 'Use --frontend-option NAME=ARG')
        require(arg.split('=',1)[0] not in ('--output','--repository-root'),
                'Capture controls the bundle destination and repository root')
        result.setdefault(name,[]).append(arg)
    return result


def publish(bundle, output, verified=None):
    from graph import project
    from vault import write_vault
    snapshot, paths = verified if verified is not None else load_bundle(bundle)
    if len(snapshot['producers']) > 1:
        from boundaries import resolve
        enriched = resolve(snapshot, paths)
        if enriched is not snapshot:
            verify_snapshot(enriched)
            write_json(bundle/'snapshot.json', enriched)
            snapshot = enriched
    graph = project(snapshot)
    write_vault(bundle/'vault', snapshot, graph, paths)
    require(not output.exists(), 'Output appeared during extraction')
    bundle.rename(output)
    print(f'{len(graph["nodes"])} notes; {len(graph["edges"])} directed workspace dependencies; {len(snapshot["relationships"])} evidence records.')
    print(f'Vault: {output / "vault"}')


def extract(workspace, output, frontend=None, options=(), scoped_options=()):
    root, output = workspace.resolve(), output.resolve()
    require(root.is_dir(), 'Workspace must be a directory')
    require(not output.exists() and not output.is_relative_to(root),
            'Output must be fresh and outside the workspace')
    routed = frontend_options(scoped_options)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gordian-extract-',dir=output.parent) as temp:
        temp = Path(temp)
        bundle = temp/'bundle'
        verified = None
        if frontend is not None:
            require(not routed, 'Use direct frontend options with --frontend')
            invoke(explicit_frontend(frontend), root, bundle, options)
        else:
            plan, state = discover(root)
            require(bool(plan), 'No supported semantic projects discovered; use --frontend for a custom producer')
            names = {name for name,_,_,_ in plan}
            require(set(routed) <= names, 'Options supplied for an undiscovered frontend')
            require(not options or len(names)==1,
                    'Mixed-language capture requires --frontend-option NAME=ARG for producer options')
            require(not any(x.split('=',1)[0] in ('--output','--repository-root') for x in options),
                    'Capture controls the bundle destination and repository root')
            captures = []
            for index,(name, scope, executable, shared_root) in enumerate(plan):
                relative = scope.relative_to(root).as_posix()
                key = name+':'+relative
                dest = temp/('capture-'+str(index))
                args = [*options,*routed.get(name,())]
                if scope != root or (shared_root and len(plan)>1):
                    args += ['--repository-root',str(root)]
                print('Capturing '+key, file=sys.stderr, flush=True)
                invoke(executable,scope,dest,args)
                captures.append((key,dest))
            require(discover(root)==(plan,state), 'Workspace discovery or source inputs changed during capture')
            # Preserve the original envelope for ordinary single-root captures.
            if len(plan)==1 and plan[0][1]==root:
                captures[0][1].rename(bundle)
            else:
                compose_bundles(captures,bundle)
            verified = load_bundle(bundle)
            snapshot, _ = verified
            for f in snapshot['files']:
                if f['workspace'] and f['available'] and f['path'].startswith('workspace/'):
                    path = root/f['path'].removeprefix('workspace/')
                    require(path.is_file() and path.resolve().is_relative_to(root)
                            and hash_file(path)==f['sha256'],
                            'Workspace source changed during capture: '+f['path'])
        publish(bundle,output,verified)


def compose(inputs, output):
    """Offline composition uses explicitly named, previously verified captures."""
    output = output.resolve()
    require(not output.exists(), 'Output must be fresh')
    bundles = []
    for arg in inputs:
        key, sep, path = arg.partition('=')
        require(sep and bool(key) and bool(path), 'Use CAPTURE=PATH for each bundle')
        source = Path(path).resolve()
        require(not output.is_relative_to(source), 'Output must be outside input bundles')
        bundles.append((key,source))
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gordian-compose-',dir=output.parent) as temp:
        bundle = Path(temp)/'bundle'
        compose_bundles(bundles,bundle)
        publish(bundle,output)
