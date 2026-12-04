"""Portable Observatory read package. Derived, not an independent semantic authority.

Called inside the CLI's fresh vault staging directory with verified bundles and
validated/generated projections. No GUI dependency, no persistent index service.
"""
from collections import defaultdict
import hashlib
from pathlib import Path
from common import require
from snapshot import canonical, digest, fingerprint
from evidence import Evidence
from roles import classify
from naming import module_paths
from analysis import analyse
from graph import project

SCHEMA = 3
PAGE = 32
BLOCK_BYTES = 256 * 1024
BLOCK_ROWS = 256
MAX_RECORD = 8 * 1024 * 1024
MAX_MEMBER = 32 * 1024 * 1024


class Package:
    def __init__(self, root):
        self.root = root
        root.mkdir()
        self.entries = {}

    def write(self, name, data):
        require(name not in self.entries, 'Duplicate Observatory artifact: '+name)
        require(len(data)<=MAX_MEMBER, 'Observatory member exceeds 32 MiB: '+name)
        dest = self.root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as f:
            f.write(data)
        self.entries[name] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        return name

    def json(self, name, value):
        return self.write(name, canonical(value).encode('utf-8'))

    def table(self, prefix, rows):
        """Sorted record blocks. A range directory suffices for exact-ID lookup.

        Every canonical record is stored once per observation. Index pages contain
        only references; a large single canonical record stays indivisible.
        """
        blocks, items, size, first, last = [], [], 2, None, None
        def flush():
            nonlocal items, size, first
            if not items:
                return
            name = self.write(f'{prefix}/{len(blocks):06d}.json', b'['+b','.join(items)+b']')
            blocks.append(dict(first=first, last=last, path=name, count=len(items)))
            items, size, first = [], 2, None
        for key, row in rows:
            require(isinstance(key, str) and (last is None or key > last), 'Noncanonical Observatory record order')
            data = canonical(dict(key=key, value=row)).encode('utf-8')
            require(len(data)+2 <= MAX_RECORD, 'Indivisible Observatory record exceeds 8 MiB')
            if items and (size+len(data)+1 > BLOCK_BYTES or len(items) >= BLOCK_ROWS):
                flush()
            if first is None:
                first = key
            last = key
            items.append(data)
            size += len(data)+1
        flush()
        return blocks

    def observation(self, name, bundle, graph, analysis, level, audit, notes):
        snapshot, paths = bundle
        ev = Evidence(snapshot, paths)
        fp = fingerprint(snapshot)
        prefix = 'observations/'+name
        require(analysis['snapshot_fingerprint']==fp and analysis['projection']==graph['parameters'], 'Observatory analysis association mismatch')
        level = len(analysis['levels'])-1 if level is None else level
        require(0 <= level < len(analysis['levels']), 'Invalid Observatory partition level')
        aid = digest(analysis)
        if audit:
            require(audit['snapshot_fingerprint']==fp and audit['analysis_id']==aid and audit['level']==level and audit['discovery_projection']==graph['parameters'], 'Observatory audit association mismatch')
        modules = module_paths(snapshot, graph, ev)
        files = []
        for i,node in sorted(graph['nodes'].items()):
            f = ev.files[i]
            source = None
            if i in paths:
                data = ev.source(i, cache=False)
                require(hashlib.sha256(data).hexdigest()==f['sha256'], 'Captured source changed: '+f['path'])
                source = self.write(f'{prefix}/sources/{i}',data)
            files.append(dict(id=i,path=f['path'],language=f['language'],sha256=f['sha256'],bytes=f['bytes'],lines=ev.loc(i) if i in paths else None,
                              available=f['available'],roles=classify(f,ev.contexts),modules=sorted(modules.get(i,())),note=notes.get(i),source=source,
                              relations=len(ev.by_file.get(i,())),entities=len(ev.entities_by_file.get(i,())),**{k:node[k] for k in ('status','isolated','active_contexts')}))
        pairs = [dict(source=e['source'],target=e['target'],kinds=e['kinds'],contexts=e['contexts'],count=len(e['evidence'])) for e in graph['edges']]
        if snapshot.get('boundary_resolution'):
            for p,e in zip(pairs,graph['edges']):
                kinds=sorted({name for i in e['evidence']
                    if (name:=ev.relations[i]['evidence'].get('metadata',{}).get('boundary_resolver'))})
                if kinds: p['boundaries']=kinds
        # Index pages for an exact selected pair, all captured records touching a
        # file/entity (explicit enrichment), and the local definition inventory.
        pages = {}
        def index(key, ids):
            ids = sorted(set(ids))
            for at in range(0,len(ids),PAGE):
                pages[f'{key}:{at//PAGE:08d}'] = ids[at:at+PAGE]
        for e in graph['edges']:
            index(f'pair:{e["source"]}:{e["target"]}',e['evidence'])
        for i in graph['nodes']:
            index('file:'+i,(r['id'] for r in ev.by_file.get(i,())))
            index('symbols:'+i,(r['id'] for r in ev.entities_by_file.get(i,())))
        for i,rs in ev.by_entity.items():
            index('entity:'+i,(r['id'] for r in rs))
        tables = {k:self.table(f'{prefix}/records/{k}',sorted(v.items())) for k,v in
                  [('relationships',ev.relations),('entities',ev.entities),('modules',ev.modules),('files',ev.files),('lookup',pages)]}
        # Analysis is already validated. Keep only the partition and scalar
        # measurements in the initial scene; inspect the exact community row lazily.
        # Reuse audit topology. A quotient SCC is not a file SCC.
        cycle_refs = defaultdict(list)
        if audit:
            cycles = []
            for scc in audit['topology']['strong_components']:
                cycles.append((scc['id'], dict(scc, kind='file-scc')))
                for i in scc['communities']:
                    cycle_refs[i].append(scc['id'])
            for group in audit['topology']['quotient_cycle_components']:
                key = 'quotient-'+digest(group)
                members = set(group)
                cycle_pairs = sorted(p for q in analysis['levels'][level]['quotient']
                               if q['source'] in members and q['target'] in members
                               for p in q['file_edges'])
                cycles.append((key, dict(id=key, kind='quotient-scc', communities=group, file_edges=cycle_pairs)))
                for i in group:
                    cycle_refs[i].append(key)
            tables['cycles']=self.table(f'{prefix}/records/cycles',sorted(cycles))
        rows = []
        levels = []
        for n,partition in enumerate(analysis['levels']):
            groups=[]
            for c in partition['communities']:
                key=f'{n:08d}:{c["id"]}'
                rows.append((key,dict(c,cycle_refs=sorted(cycle_refs[c['id']])) if audit and n==level else c))
                groups.append(dict(id=c['id'],label=c['label'],members=c['members'],key=key,
                                   metrics={k:v for k,v in c.items() if type(v) in (int,float) or v is None}))
            levels.append(groups)
        tables['communities']=self.table(f'{prefix}/records/communities',sorted(rows))
        scopes=[]
        if audit:
            rows=[]
            for kind,values in [('seam',audit['seams']),('island',audit['islands'])]:
                for row in values:
                    key=kind+':'+row['id']; rows.append((key,row))
                    scopes.append(dict(key=key,id=row['id'],kind=kind,label=row['label'],members=row['members']))
            tables['scopes']=self.table(f'{prefix}/records/scopes',sorted(rows))
        overview=self.json(prefix+'/overview.json',dict(schema=SCHEMA,snapshot_fingerprint=fp,projection=graph['parameters'],
                    analysis_id=aid,audit_id=digest(audit) if audit else None,level=level,files=files,pairs=pairs,levels=levels,scopes=scopes,
                    analysis_config={k:analysis[k] for k in ('algorithm','dependency_version','weighting','hierarchy','naming','resolution','seed')},
                    audit_config=audit['parameters'] if audit else None,producers=snapshot['producers'],contexts=sorted(snapshot['contexts'],key=lambda r:r['id']),
                    coverage={k:snapshot[k] for k in ('status','coverage','diagnostics','limitations','omitted_units')},
                    boundary_resolution=snapshot.get('boundary_resolution',{}),capture_selection=snapshot['selection'],revision=(snapshot.get('provenance') or {}).get('revision')))
        return dict(snapshot_fingerprint=fp,projection=graph['parameters'],analysis_id=aid,audit_id=digest(audit) if audit else None,
                    level=level,overview=overview,tables=tables)

    def comparison(self, result, name, before, after, retrieval=None):
        require(result['comparison_id']==digest({k:v for k,v in result.items() if k!='comparison_id'}),'Comparison digest mismatch')
        require([result['before_snapshot'],result['after_snapshot']]==[before['snapshot_fingerprint'],after['snapshot_fingerprint']], 'Comparison snapshot mismatch')
        require(result['compared_projection']==[before['projection'],after['projection']], 'Comparison projection mismatch')
        require(result['compatibility']['status'] not in ('incompatible','not-comparable'),'Comparison is not semantically comparable')
        prefix='comparisons/'+name
        # The complete comparison stays in the existing History export or CLI
        # output. Interactive rows retain pair identities, qualification and
        # counts, while evidence is addressed through the actual observations.
        def pair(r):
            row=dict(status=r['status'], before=r['before']['files'] if r['before'] else None,
                     after=r['after']['files'] if r['after'] else None)
            if 'limitations' in r:
                row['limitations']=r['limitations']
            return row
        omit={'inventory','dependencies','file_correspondence','entity_correspondence','entity_ambiguities','entity_unmatched','entity_changes','enrichment'}
        info={k:v for k,v in result.items() if k not in omit}
        info['inventory']=[dict(status=r['status'],before=r['before']['id'] if r['before'] else None,after=r['after']['id'] if r['after'] else None,metadata_changes=r['metadata_changes']) for r in result['inventory']]
        # Scene correspondence contains workspace files only.
        info['file_correspondence']={r['before']:r['after'] for r in info['inventory'] if r['before'] and r['after'] and result['file_correspondence'].get(r['before'])==r['after']}
        info['dependencies']=[pair(r) for r in result['dependencies']]
        if result.get('enrichment'):
            info['enrichment']={k:v for k,v in result['enrichment'].items() if k!='dependencies'}
            info['enrichment']['detail']='Complete enrichment pair evidence is available in the Core comparison output.'
        detail=result.get('entity_changes') or {}
        groups=detail.get('changed_groups',[])
        tables={'entity_changes':self.table(prefix+'/entities',((f'{n:08d}',r) for n,r in enumerate(groups))),
                'entity_correspondence':self.table(prefix+'/correspondence',sorted(result['entity_correspondence'].items())),
                'file_correspondence':self.table(prefix+'/file-correspondence',sorted(result['file_correspondence'].items()))}
        if retrieval is not None: info['scope_retrieval']=retrieval
        info['entity_detail']={k:v for k,v in detail.items() if k!='changed_groups'} | {'count':len(groups)}
        return dict(id=result['comparison_id'],overview=self.json(prefix+'/overview.json',info),tables=tables)

    def finish(self, observations, comparisons):
        # The root manifest is a commit pointer; CLI publishes the entire vault
        # by rename. Raw byte hashes avoid cross-language JSON number semantics.
        data=canonical(dict(schema=SCHEMA,page_size=PAGE,observations=observations,comparisons=comparisons,entries=self.entries)).encode('utf-8')
        self.write('catalog.json',data)
        (self.root/'manifest.json').write_text(canonical(dict(schema=SCHEMA,catalog=self.entries['catalog.json'])),encoding='utf-8')


def write_observatory(vault, bundle, graph, notes, analysis=None, level=None, audit=None,
                      *, baseline=None, comparison=None, scoped=None, baseline_analysis=None, retrieval=None):
    """One package, optionally two actual states in P4's compared projections.

    Analyses for matched-context graphs are explicitly regenerated where the
    original analysis does not describe that exact projection. Comparison scope
    identities and original analysis/audit provenance are never rewritten.
    """
    def scene_analysis(bundle, g, original):
        if original and original['projection']==g['parameters']:
            return original
        config={k:original[k] for k in ('resolution','seed')} if original else {}
        return analyse(bundle[0],g,bundle[1],**config)
    p=Package(vault/'gordian')
    analysis=scene_analysis(bundle,graph,analysis)
    observations={}
    if baseline:
        bg=project(baseline[0],**comparison['compared_projection'][0])
        ba=scene_analysis(baseline,bg,baseline_analysis)
        observations['before']=p.observation('before',baseline,bg,ba,None,None,{})
    observations['after']=p.observation('after',bundle,graph,analysis,level,audit,notes)
    comparisons=[]
    if comparison:
        comparisons.append(p.comparison(comparison,'workspace',observations['before'],observations['after'],retrieval))
        if scoped:
            comparisons.append(p.comparison(scoped,'scope',observations['before'],observations['after'],retrieval))
    p.finish(observations,comparisons)
