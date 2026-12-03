#!/usr/bin/env python3
"""Repeatable synthetic P2 workload, not a native semantic or Bawi benchmark."""
import hashlib
import json
import tempfile
import time
import statistics
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import networkx
from snapshot import digest, verify_snapshot, load_bundle, write_json
from graph import project
from analysis import analyse, validate_analysis
from audit import discover, validate_audit
from vault import write_vault


def make_bundle(root, groups=20, per_group=25):
    root.mkdir(); (root/'sources').mkdir()
    s=dict(schema=3,producers={'fixture':{'compatibility':{'engine':'benchmark'}}},selection={},status='partial_static',limitations=['Synthetic graph; no HIR evidence.'],omitted_units=[],coverage={},diagnostics={},file_coverage=[],diagnostic_sites=[],contexts=[],modules=[],files=[],entities=[],relationships=[])
    def row(table,**fields):
        i=digest(fields);s[table].append(dict(id=i,**fields));return i
    ctx=row('contexts',producer='fixture',label='Example',package='example',root='workspace/src/lib.rs',member=True,anchor={'name':'example'},configuration={},deps=[])
    data=b'// synthetic line\n'*80; checksum=hashlib.sha256(data).hexdigest()
    ids=[]; entities=[]
    for k in range(groups*per_group):
        path=f'workspace/src/group_{k//per_group}/file_{k%per_group}.rs';i=digest(path);ids.append(i)
        (root/'sources'/i).write_bytes(data)
        s['files'].append(dict(id=i,path=path,workspace=True,available=True,generated=False,language='rust',encoding='utf-8',scope='workspace',roles={'implementation':['fixture']},sha256=checksum,bytes=len(data),inventoried=True,active_contexts=[ctx],referenced=True))
        site=dict(file=i,bytes=[0,1]);m=row('modules',context=ctx,path=[f'group_{k//per_group}',f'file_{k%per_group}'],source=site)
        entities.append(row('entities',module=m,context=ctx,kind='function',name='synthetic',qualified='synthetic',source=site))
    for k,a in enumerate(ids):
        group,offset=divmod(k,per_group)
        targets={group*per_group+(offset+d)%per_group for d in (-2,-1,1,2,5)}
        if offset%5==0: targets.add(((group+1)%groups)*per_group+offset)
        for j in sorted(targets):
            for n,kind in enumerate(('call','call','type','import')):
                row('relationships',kind=kind,facets={'call':['behaviour'],'type':['structure'],'import':['api']}[kind],context=ctx,owner=entities[k],target=entities[j],site=dict(file=a,bytes=[n,n+1]),target_site=None,from_file=a,to_file=ids[j],resolution='resolved',evidence={})
    verify_snapshot(s);write_json(root/'snapshot.json',s)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);bundle=root/'bundle';make_bundle(bundle)
        timing={}
        def timed(name,func):
            start=time.perf_counter();result=func();timing.setdefault(name,[]).append(time.perf_counter()-start);return result
        for trial in range(3):
            s,paths=timed('bundle load/verification',lambda:load_bundle(bundle))
            g=timed('behaviour projection',lambda:project(s,'behaviour'))
            a=timed('analysis',lambda:analyse(s,g,paths))
            r=timed('community audit',lambda:discover(s,paths,a,g,budget=1200))
            f=timed('file audit',lambda:discover(s,paths,a,g,method='file',seed=s['files'][0]['id'],budget=1200))
            seam=timed('seam audit',lambda:discover(s,paths,a,g,method='seam',seed=r['seams'][0]['id'],budget=1200))
            timed('analysis/audit validation',lambda:validate_audit(s,paths,a,validate_analysis(s,paths,a),r))
            out=root/f'vault-{trial}';timed('vault export',lambda:write_vault(out,s,g,paths,a,audit=r))
        print(json.dumps(dict(files=len(g['nodes']),edges=len(g['edges']),evidence=len(s['relationships']),levels=[len(l['communities']) for l in a['levels']],seams=len(r['seams']),islands=len(r['islands']),file_islands=len(f['islands']),seam_islands=len(seam['islands']),audit_json_bytes=len(json.dumps(r).encode()),vault_bytes=sum(p.stat().st_size for p in out.rglob('*') if p.is_file()),median_seconds={k:round(statistics.median(v),4) for k,v in timing.items()}),indent=2))

if __name__=='__main__':main()
