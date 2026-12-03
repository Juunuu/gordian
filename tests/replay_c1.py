#!/usr/bin/env python3
"""Exercise the production capture parser using archived Stage 0C1 native traces.

This does not execute Cargo or HIR. A local placeholder represents an already-recorded
proc-macro artifact solely for the adapter's file-existence check; never load it.
"""
from pathlib import Path
import sys
import tempfile
import json
import shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frontends.rust.capture import assemble, cfg_key, reconcile


def replay(archive_dir):
    archive=Path(archive_dir)
    raw=archive/'raw/x86_64-unknown-linux-gnu'
    oldmeta=json.loads((raw/'metadata.json').read_text()); oldroot=oldmeta['workspace_root']
    archived=json.loads((raw/'units.json').read_text())
    with tempfile.TemporaryDirectory(prefix='gordian-replay-') as td:
        root=Path(td)/'fixture';shutil.copytree(archive/'fixture',root)
        captures=str(Path(oldroot).parent.parent/'capture-state-clean')
        # Keep the original unit graph and exact argument shapes, remapping only fixture and artifact paths.
        def remap(obj):
            if isinstance(obj,str):return obj.replace(oldroot,str(root)).replace(captures,str(Path(td)/'artifacts'))
            if isinstance(obj,list):return [remap(x) for x in obj]
            if isinstance(obj,dict):return {k:remap(v) for k,v in obj.items()}
            return obj
        meta=remap(oldmeta); records=[]
        for trace in sorted((raw/'trace').glob('*.json')):
            r=json.loads(trace.read_text());r['exit']=0;r['artifacts']=[]
            for line in trace.with_suffix('.stderr').read_text().splitlines():
                try:m=json.loads(line)
                except ValueError:continue
                if m.get('$message_type')=='artifact' and m.get('emit') in ('metadata','link'):
                    r['artifacts'].append(m['artifact'])
            r=remap(r)
            for f in r['artifacts']:
                if f.endswith('.so'):
                    p=Path(f); assert p.is_relative_to(td),f;p.parent.mkdir(parents=True,exist_ok=True);p.touch()
            records.append(r)
        units,project,omitted=assemble(records,meta,'/unloaded-sysroot')
        messages=[remap(json.loads(line)) for line in (raw/'cargo.jsonl').read_text().splitlines() if line.startswith('{')]
        reconcile(messages,units,omitted)
        expected=remap(archived)
        assert len(units)==len(expected)
        for a,b in zip(units,expected):
            assert a['root']==b['root'];assert cfg_key(a['cfg'])==cfg_key(b['cfg']);assert a['test']==b['test'];assert a['deps']==sorted(b['deps'],key=lambda d:d['name'])
        print(f'PASS archived C1 native capture replay: {len(units)} observed units, {sum(len(u["deps"]) for u in units)} exact extern edges, {len(omitted)} omissions')

if __name__=='__main__':replay(sys.argv[1])
