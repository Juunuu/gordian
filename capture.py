"""Capture Cargo-observed units. No dependency or cfg inference is performed here."""
from pathlib import Path
import collections
import json
import os
import subprocess

PIN = 'b940084d7eb6a299eb4bfeb8e34901bc051e7ac4'
TOOLCHAIN = '1.99.0'
HOST = 'x86_64-unknown-linux-gnu'

class MapError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise MapError(message)


def run(args, **kw):
    return subprocess.run(args, check=True, **kw)


def values(args, flag):
    out = []
    for i, arg in enumerate(args):
        if arg == flag:
            require(i + 1 < len(args), f'Missing argument for {flag}')
            out.append(args[i+1])
        elif arg.startswith(flag + '='):
            out.append(arg[len(flag)+1:])
    return out


def one(args, flag, default=None):
    vals = values(args, flag)
    require(len(vals) <= 1, f'Repeated compiler option: {flag}')
    return vals[0] if vals else default


def full(path, cwd):
    return str((Path(cwd) / path).resolve())


def cfg_key(atoms):
    # rust-analyzer intrinsically treats cfg(true) as true.
    return tuple(sorted(set(atoms) - {'true'}))


def verify_toolchain(env):
    rustc = run(['rustup', 'which', '--toolchain', TOOLCHAIN, 'rustc'], env=env,
                stdout=subprocess.PIPE, text=True).stdout.strip()
    version = run([rustc, '-vV'], env=env, stdout=subprocess.PIPE, text=True).stdout
    require(f'commit-hash: {PIN}' in version.splitlines(), 'Unexpected compiler revision')
    require(f'host: {HOST}' in version.splitlines(), 'Only native Linux x86-64 is supported')
    sysroot = run([rustc, '--print', 'sysroot'], env=env, stdout=subprocess.PIPE, text=True).stdout.strip()
    require((Path(sysroot) / 'lib/rustlib/src/rust/library').is_dir(), 'Install rust-src for the pinned toolchain')
    return rustc, sysroot


def assemble(records, metadata, sysroot):
    """Resolve exact extern artifact edges, rejecting incomplete/ambiguous captures."""
    targets = collections.defaultdict(list)
    members = set(metadata['workspace_members'])
    for package in metadata['packages']:
        manifest = str(Path(package['manifest_path']).resolve())
        for target in package['targets']:
            targets[manifest].append((package, target, str(Path(target['src_path']).resolve())))
    units, omitted = [], []
    for record in records:
        args, cwd = record['args'], record['cwd']
        require(record['print_exit'] == 0 and record['exit'] == 0, 'Incomplete compiler trace')
        env = record['env']
        require(one(args, '--target', HOST) == HOST, 'Mixed host/target analysis is unsupported')
        require(one(args, '--sysroot', sysroot) == sysroot, 'Custom sysroot is unsupported')
        require(not any(a.startswith('@') or a.startswith('-Z') for a in args), 'Compiler response files / unstable options unsupported')
        require(not any(a.startswith(('target-cpu=', 'target-feature=', 'target-abi=')) for a in args), 'Custom target CPU/features/ABI unsupported')
        manifest = env.get('CARGO_MANIFEST_PATH') or str(Path(env.get('CARGO_MANIFEST_DIR', cwd)) / 'Cargo.toml')
        candidates = targets.get(full(manifest, cwd), [])
        # Locate root using metadata rather than assuming argument order. Cargo supplies a source positional argument.
        paths = {full(a, cwd) for a in args if not a.startswith('-') and a.endswith('.rs')}
        name = one(args, '--crate-name')
        crate_types = set(values(args, '--crate-type'))
        matches = [(p, t, r) for p, t, r in candidates if r in paths and t['name'].replace('-', '_') == name]
        if len(matches) != 1:
            # Cargo custom-build uses a generated compiler crate name; exact entry path is authoritative.
            matches = [(p, t, r) for p, t, r in candidates if r in paths and 'custom-build' in t['kind']]
        require(len(matches) == 1, f'Cannot uniquely identify Cargo target {name} ({manifest})')
        package, target, root = matches[0]
        edition = one(args, '--edition', target.get('edition', package.get('edition', '2015')))
        artifacts = sorted({full(p, cwd) for p in record['artifacts']})
        require(artifacts, f'No artifact notifications for {name}')
        proc = 'proc-macro' in target['kind'] or 'proc-macro' in crate_types
        dylibs = [a for a in artifacts if a.endswith('.so')]
        if proc and not dylibs:
            omitted.append({'package':package['name'], 'package_id':package['id'], 'root':root, 'target_name':target['name'], 'target_kind':target['kind'], 'test':'--test' in args, 'cfg':list(cfg_key(record['cfg'])), 'reason':'metadata-only proc macro; no loadable dylib', 'artifacts':artifacts})
            continue
        require(not proc or len(dylibs) == 1, f'Ambiguous proc macro artifact: {name}')
        # Keep env only in the private project JSON; never export it to the vault or snapshot.
        clean_env = {k:v for k,v in env.items() if k not in ('GORDIAN_TRACE','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_MAKEFLAGS')}
        unit = dict(root=root, name=name, package=package['name'], version=package['version'],
                    package_id=package['id'], manifest=str(Path(manifest).resolve()),
                    target_name=target['name'], target_kind=target['kind'], edition=edition,
                    crate_types=sorted(crate_types), emit=sorted((one(args,"--emit","") or "").split(",")),
                    target=HOST, host_unit=not bool(values(args,'--target')), test='--test' in args,
                    member=package['id'] in members, cfg=list(cfg_key(record['cfg'])), env=clean_env,
                    artifacts=artifacts, externs=values(args,'--extern'), cwd=cwd, proc=proc,
                    dylib=dylibs[0] if proc else None)
        units.append(unit)
    require(units, 'No compiler invocations captured')
    owners = {}
    for i,u in enumerate(units):
        for a in u['artifacts']:
            require(a not in owners, f'Artifact has multiple compiler owners: {a}')
            owners[a] = i
    crates = []
    for u in units:
        deps = []
        for ext in u['externs']:
            alias, sep, artifact = ext.partition('=')
            if not sep:
                require(alias in ('proc_macro','core','std','alloc','test'), f'Unbound extern: {alias}')
                continue
            require(':' not in alias, f'Unsupported extern modifier: {alias}')
            path = full(artifact, u['cwd'])
            require(path in owners, f'Uncaptured extern artifact: {path}')
            deps.append({'name':alias,'crate':owners[path]})
        u['deps'] = sorted(deps,key=lambda d:d['name'])
        include = [str(Path(u['manifest']).parent)]
        if u['env'].get('OUT_DIR'):
            include.append(u['env']['OUT_DIR'])
        crate = dict(root_module=u['root'], display_name=u['name'], edition=u['edition'], target=HOST,
                     cfg=u['cfg'], env=u['env'], deps=u['deps'], source={'include_dirs':include,'exclude_dirs':[]},
                     is_proc_macro=u['proc'], is_workspace_member=u['member'], proc_macro_cwd=u['cwd'])
        if u['proc']:
            require(Path(u['dylib']).is_file(), f'Missing proc macro dylib: {u["name"]}')
            crate['proc_macro_dylib_path'] = u['dylib']
        crates.append(crate)
    require(any(u['member'] for u in units),'No workspace member compilation units captured')
    project = dict(sysroot=sysroot,sysroot_src=sysroot+'/lib/rustlib/src/rust/library',crates=crates,exact_crate_cfg=True)
    return units, project, omitted


def reconcile(messages, units, omitted):
    """Match each Cargo artifact to its exact compiler unit. Build scripts have a
    Cargo-renamed executable; accept only its observed hash-directory and target.
    All other matches require the actual notified artifact paths."""
    captured = units + omitted
    matched = set()
    for m in messages:
        if m.get('reason') != 'compiler-artifact': continue
        src = absolute_path(m['target']['src_path'])
        files = {absolute_path(f) for f in m['filenames']}
        require(files, f'Cargo artifact has no filenames: {src}')
        candidates = []
        for i, u in enumerate(captured):
            if (u['package_id'],u['root'],u['target_name'],u['target_kind'],u['test']) != (m['package_id'],src,m['target']['name'],m['target']['kind'],m['profile']['test']): continue
            features = {json.loads(a.split("=",1)[1]) for a in u['cfg'] if a.startswith('feature="') and a.endswith('"')}
            if features != set(m['features']): continue
            artifacts = set(u['artifacts'])
            if files <= artifacts:
                candidates.append(i)
            elif 'custom-build' in u['target_kind'] and len(files)==len(artifacts)==1:
                f, a = Path(next(iter(files))), Path(next(iter(artifacts)))
                if f.name=='build-script-build' and f.parent==a.parent and a.name.startswith('build_script_build-') and a.name.removeprefix('build_script_build-')==a.parent.name.rsplit('-',1)[-1]:
                    candidates.append(i)
        require(len(candidates)==1, f'Cargo artifact without unique captured unit: {src}: {sorted(files)}')
        require(candidates[0] not in matched, f'Duplicate Cargo artifact for captured unit: {src}')
        matched.add(candidates[0])
    require(len(matched)==len(captured), 'Captured compiler units missing from Cargo artifact stream')


def absolute_path(path):
    return str(Path(path).resolve())


def capture(root, state, tool_dir, features, all_features, no_default_features, tests, offline, packages=(), before_capture=None):
    env = os.environ.copy()
    env['RUSTUP_TOOLCHAIN'] = TOOLCHAIN
    rustc,sysroot = verify_toolchain(env)
    env.update(RUSTC=rustc,RUSTC_WRAPPER='',RUSTC_WORKSPACE_WRAPPER='',CARGO_INCREMENTAL='0',
               CARGO_TARGET_DIR=str(state/'target'),CARGO_BUILD_BUILD_DIR=str(state/'target'))
    # Refuse nonstandard preconfigured compiler flags rather than silently changing the requested semantics.
    flags = []
    if features: flags += ['--features',','.join(features)]
    if all_features: flags += ['--all-features']
    if no_default_features: flags += ['--no-default-features']
    if offline: flags += ['--offline']
    metadata = json.loads(run(['cargo','metadata','--locked','--format-version','1','--filter-platform',HOST,*flags],
                              cwd=root,env=env,stdout=subprocess.PIPE,text=True).stdout)
    root = Path(metadata['workspace_root']).resolve()
    if before_capture: before_capture(root,metadata)
    trace = state/'trace'; trace.mkdir(mode=0o700)
    env.update(RUSTC_WRAPPER=str(tool_dir/'rustc_capture.py'), GORDIAN_TRACE=str(trace))
    command = ['cargo','check','--locked',*([arg for p in packages for arg in ('--package',p)] if packages else ['--workspace']),'--target',HOST,
               *(['--all-targets'] if tests else ['--lib','--bins']), '--message-format=json',*flags]
    import sys
    with (state/'cargo.jsonl').open('w') as output:
        with subprocess.Popen(command,cwd=root,env=env,stdout=subprocess.PIPE,text=True) as proc:
            for line in proc.stdout:
                output.write(line)
                if line.startswith('{'):
                    msg=json.loads(line)
                    if msg.get('reason')=='compiler-message' and msg['message'].get('rendered'):
                        print(msg['message']['rendered'],file=sys.stderr,end='')
            if proc.wait(): raise subprocess.CalledProcessError(proc.returncode,command)
    messages = [json.loads(l) for l in (state/'cargo.jsonl').read_text().splitlines() if l.startswith('{')]
    require(any(m.get('reason')=='build-finished' and m.get('success') for m in messages),'Cargo did not report successful completion')
    require(not any(m.get('reason')=='compiler-artifact' and m.get('fresh') for m in messages),'Unexpected cached Cargo unit in fresh capture')
    records = [json.loads(p.read_text()) for p in sorted(trace.glob('*.json'))]
    units,project,omitted = assemble(records,metadata,sysroot)
    reconcile(messages,units,omitted)
    (state/'rust-project.json').write_text(json.dumps(project))
    (state/'metadata.json').write_text(json.dumps(metadata))
    return root, metadata, units, omitted, env
