#!/usr/bin/env python3
"""Independent Rust semantic frontend; produces a canonical bundle, no analysis."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from common import require, MapError
from snapshot import write_json, verify_snapshot
from frontends.rust.capture import capture, HOST, TOOLCHAIN
from frontends.rust.normalize import RustSnapshot

class Facts:
    def __init__(self,path): self.path=path
    def __iter__(self):
        with self.path.open(encoding='utf-8') as f:
            for line in f:
                yield json.loads(line)


def source_state(root,metadata):
    """Detect changes to workspace source/manifests during semantic extraction."""
    members=set(metadata['workspace_members'])
    result={}
    for p in metadata['packages']:
        if p['id'] not in members: continue
        for base,dirs,files in os.walk(Path(p['manifest_path']).parent,followlinks=False):
            dirs[:]=[d for d in dirs if d not in ('.git','target','.build','.obsidian') and not (Path(base)/d).is_symlink()]
            for name in files:
                f=Path(base)/name
                if (f.suffix=='.rs' or name in ('Cargo.toml','Cargo.lock')) and not f.is_symlink():
                    result[str(f.resolve())]=hashlib.sha256(f.read_bytes()).hexdigest()
    for path in (root/'Cargo.toml',root/'Cargo.lock'):
        if path.is_file(): result[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def extract(a):
    import resource # Native Linux extraction timings only; offline commands are portable Python.
    require(a.trust_workspace,'Pass --trust-workspace only for repositories whose build scripts and proc macros you trust; Cargo executes code.')
    root=a.workspace.resolve(); require((root/'Cargo.toml').is_file(),'Workspace must contain Cargo.toml')
    repository=a.repository_root.resolve() if a.repository_root else None
    require(repository is None or root.is_relative_to(repository),'Cargo project must be inside repository root')
    output=a.output.resolve(); require(not output.exists(),'Output already exists; choose a fresh output directory to preserve notes')
    require(not output.is_relative_to(root),'Output must be outside the input workspace')
    engine=a.engine.resolve(); require(engine.is_file() and os.access(engine,os.X_OK),'Run ./build.sh first')
    output.parent.mkdir(parents=True,exist_ok=True)
    total_start=time.monotonic()
    # Do not expose the private trace (contains full compiler environment).
    with tempfile.TemporaryDirectory(prefix='gordian-capture-') as temp:
        state=Path(temp); start=time.monotonic()
        print('Capturing native Cargo compilation units…',file=sys.stderr)
        before={}
        def record_inputs(root, metadata):
            before.update(source_state(root,metadata))
        root,metadata,units,omitted,env=capture(root,state,HERE,a.features,a.all_features,a.no_default_features,a.tests,a.offline,a.package,record_inputs)
        require(not output.is_relative_to(root),'Output must be outside the workspace root')
        require(source_state(root,metadata)==before,'Workspace source changed during Cargo capture')
        capture_seconds=time.monotonic()-start
        print(f'Captured {len(units)} units; extracting HIR relationships…',file=sys.stderr)
        raw=state/'facts.jsonl'
        start=time.monotonic()
        engine_timings={}
        command=[str(engine),str(root),str(state/'metadata.json'),str(state/'rust-project.json')]
        with raw.open('w') as stdout:
            with subprocess.Popen(command,cwd=root,env=env,stdout=stdout,stderr=subprocess.PIPE,text=True) as proc:
                for line in proc.stderr:
                    print(line,end='',file=sys.stderr,flush=True)
                    key,sep,value=line.strip().partition('=')
                    if sep and key in ('load_seconds','extract_seconds'):
                        try: engine_timings['hir_'+key]=float(value)
                        except ValueError: pass
                if proc.wait(): raise subprocess.CalledProcessError(proc.returncode,command)
        extract_seconds=time.monotonic()-start
        require(source_state(root,metadata)==before,'Workspace source changed during extraction; retry on a stable checkout')
        selection=dict(target=HOST,toolchain=TOOLCHAIN,features=sorted(a.features),all_features=a.all_features,
                       no_default_features=a.no_default_features,all_targets=a.tests,packages=sorted(a.package))
        print('Validating semantic identities and bundling source…',file=sys.stderr)
        start=time.monotonic()
        require(repository is None or root.is_relative_to(repository),'Cargo workspace escaped repository root')
        if repository is not None: selection['project_root']=root.relative_to(repository).as_posix()
        converter=RustSnapshot(root,metadata,units,omitted,Facts(raw),selection,repository_root=repository)
        snapshot=converter.convert()
        snapshot['producers']['rust']['compatibility']['extractor_sha256']=hashlib.sha256(engine.read_bytes()).hexdigest()
        snapshot['producers']['rust']['compatibility']['normalizer_sha256']=hashlib.sha256((HERE/'normalize.py').read_bytes()).hexdigest()
        snapshot['provenance']=git_provenance(root)
        snapshot['provenance']['inputs']={converter.logical(p):h for p,h in sorted(before.items())}
        normalization_seconds=time.monotonic()-start
        print(f"Normalized {len(snapshot['relationships']):,} relationships in {normalization_seconds:.2f}s",file=sys.stderr,flush=True)
        start=time.monotonic()
        verify_snapshot(snapshot)
        # Stage all public files on the destination filesystem and publish only after validation.
        staging=Path(tempfile.mkdtemp(prefix='.gordian-output-',dir=output.parent))
        try:
            # Retain the exact source bytes used by the snapshot, including temporary generated files.
            # This is a portable, immutable input bundle, not another semantic representation.
            start=time.monotonic()
            sources=staging/'sources'; sources.mkdir()
            paths={}
            for f in snapshot['files']:
                if f['workspace'] and f['available']:
                    data=converter.path_by_id[f['id']].read_bytes()
                    require(hashlib.sha256(data).hexdigest()==f['sha256'],'Source changed before bundling: '+f['path'])
                    paths[f['id']]=sources/f['id'];paths[f['id']].write_bytes(data)
            bundle_seconds=time.monotonic()-start
            write_json(staging/'snapshot.json',snapshot)
            write_json(staging/'run.json',dict(capture_seconds=capture_seconds,extraction_seconds=extract_seconds,
                                               raw_fact_bytes=raw.stat().st_size,normalization_seconds=normalization_seconds,bundle_seconds=bundle_seconds,peak_self_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,peak_waited_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,total_seconds=time.monotonic()-total_start,**engine_timings))
            require(source_state(root,metadata)==before,'Workspace source changed before publication')
            require(not output.exists(),'Output appeared during extraction; refusing to overwrite')
            staging.rename(output)
        finally:
            if staging.exists(): shutil.rmtree(staging)
        print(f'Observation bundle: {output}',file=sys.stderr)


def git_provenance(root):
    def query(*args):
        try:
            return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL,text=True).strip()
        except (OSError,subprocess.CalledProcessError): return None
    revision=query('rev-parse','HEAD')
    status=query('status','--porcelain','--untracked-files=normal') if revision else None
    return dict(revision=revision,dirty=bool(status) if status is not None else None)


def main():
    e=argparse.ArgumentParser(description=__doc__)
    e.add_argument('workspace',type=Path)
    e.add_argument('--output',type=Path,required=True)
    e.add_argument('--repository-root',type=Path,help='Common logical root for a nested Cargo workspace')
    e.add_argument('--trust-workspace',action='store_true',help='Allow Cargo build scripts and proc macros to execute')
    e.add_argument('--package',action='append',default=[],help='Select a Cargo package; repeatable')
    e.add_argument('--features',action='append',default=[],help='Cargo feature(s); repeatable or comma-separated')
    e.add_argument('--all-features',action='store_true');e.add_argument('--no-default-features',action='store_true')
    e.add_argument('--tests',action='store_true',help='Capture all Cargo targets, including tests and examples')
    e.add_argument('--offline',action='store_true');e.add_argument('--engine',type=Path,default=ROOT/'.build/gordian-engine')
    try: extract(e.parse_args())
    except (MapError,subprocess.CalledProcessError,OSError,ValueError,KeyError,TypeError) as ex:
        print(f'Rust extraction failed: {ex}',file=sys.stderr);return 1
    return 0

if __name__=='__main__': sys.exit(main())
