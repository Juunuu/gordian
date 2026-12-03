"""Canonical observation serialization and integrity validation."""
from pathlib import Path
import hashlib
import json
from common import require


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')


def site_file(span):
    """File attributed to an observation; derived locations retain their origin."""
    if not span: return None
    return span.get('file') or span.get('attributed_file') or site_file(span.get('origin'))


def verify_snapshot(s):
    """Check serialized IDs and referential integrity at the external boundary.

    This cannot establish semantic truth independently of the captured engine.
    """
    require(s.get('schema')==3,'Unsupported snapshot schema')
    require(s.get('status') in ('partial_static','degraded_static'),'Unknown observation status')
    require(isinstance(s.get('selection'),dict) and isinstance(s.get('coverage'),dict) and isinstance(s.get('diagnostics'),dict),'Invalid observation metadata')
    require(isinstance(s.get('limitations'),list) and all(isinstance(x,str) for x in s['limitations']),'Invalid limitations')
    def table(name, key):
        result={}
        for row in s[name]:
            ident=row['id']
            require(isinstance(ident,str) and len(ident)==64 and all(c in '0123456789abcdef' for c in ident),f'Invalid {name} ID')
            require(ident==digest(key(row)) and ident not in result,f'Invalid or duplicate {name} identity')
            result[ident]=row
        return result
    def descriptor(row): return {k:v for k,v in row.items() if k!='id'}
    producers=s['producers']; require(isinstance(producers,dict) and bool(producers),'Missing semantic producers')
    for key,p in producers.items():
        require(isinstance(key,str) and bool(key) and isinstance(p.get('compatibility'),dict),'Invalid semantic producer')
    # Composition metadata is descriptive, but historical comparability relies
    # on its capture ownership. Validate it before offline consumers use it.
    reports = {}
    for name,p in producers.items():
        if 'captures' not in p: continue
        require(isinstance(p['captures'],dict) and bool(p['captures']),'Invalid producer captures')
        for key,r in p['captures'].items():
            require(isinstance(key,str) and bool(key) and key not in reports and isinstance(r,dict),
                    'Invalid or duplicate capture name')
            require(r.get('status') in ('partial_static','degraded_static') and
                    isinstance(r.get('selection'),dict) and isinstance(r.get('omitted_units'),list) and
                    isinstance(r.get('limitations'),list) and all(isinstance(v,str) for v in r['limitations']),
                    'Invalid capture report')
            for field in ('coverage','diagnostics'):
                require(isinstance(r.get(field),dict) and all(type(v) is int and v>=0 for v in r[field].values()),
                        'Invalid capture counters')
            reports[key]=r
    if reports:
        require(all('captures' in p for p in producers.values()) and
                s['selection'].get('captures')=={k:r['selection'] for k,r in reports.items()},
                'Capture selection differs from producer reports')
        require((s['status']=='degraded_static')==any(r['status']=='degraded_static' for r in reports.values()),
                'Capture status differs from producer reports')
    contexts=table('contexts',descriptor)
    files=table('files',lambda r:r['path'])
    modules=table('modules',descriptor)
    entities=table('entities',descriptor)
    relations=table('relationships',descriptor)
    def link(value,t,nullable=False):
        require((value is None and nullable) or value in t,'Dangling snapshot reference')
    def span(site):
        if site is None: return
        if 'file' in site:
            link(site['file'],files)
            bounds=site['bytes']
            if bounds is None: return # inclusion target, not literal span
            a,b=bounds;size=files[site['file']]['bytes']
            require(type(a) is int and type(b) is int and 0<=a<=b and (size is None or b<=size),'Invalid snapshot span')
        else:
            a,b=site['derived_bytes']; require(type(a) is int and type(b) is int and 0<=a<=b,'Invalid derived span')
            span(site['origin']);span(site['mapping']);link(site['attributed_file'],files,True)
    for c in contexts.values():
        require(c['producer'] in producers and isinstance(c['label'],str) and isinstance(c['anchor'],dict) and isinstance(c['configuration'],dict),'Invalid semantic context')
        require(isinstance(c['root'],str) and isinstance(c.get('member'),bool) and isinstance(c.get('package'),str),'Invalid context descriptor')
        for _,dep in c.get('deps',[]): link(dep,contexts)
    for f in files.values():
        require(isinstance(f['language'],str) and f['encoding']=='utf-8' and isinstance(f['roles'],dict) and f['scope'] in ('workspace','external','runtime','other'),'Invalid source descriptor')
        require(f['workspace']==(f['scope']=='workspace'),'Source ownership differs from scope')
        require(all(isinstance(k,str) and isinstance(v,list) and all(isinstance(x,str) for x in v) for k,v in f['roles'].items()),'Invalid source roles')
        require(all(p not in ('','.','..') for p in f['path'].split('/')),'Invalid logical source path')
        for c in f['active_contexts']:link(c,contexts)
        for c,roles in f.get('context_roles',{}).items():
            require(c in f['active_contexts'],'Role context is not active for source')
            require(all(isinstance(k,str) and isinstance(v,list) and all(isinstance(x,str) for x in v) for k,v in roles.items()),'Invalid context source roles')
        require(len(f['active_contexts'])==len(set(f['active_contexts'])), 'Duplicate active context')
        if f['workspace'] and f['available']:
            require(type(f['bytes']) is int and f['bytes']>=0, 'Invalid captured source length')
            h=f['sha256']
            require(isinstance(h,str) and len(h)==64 and all(c in '0123456789abcdef' for c in h), 'Invalid captured source hash')
        else:
            require(f['bytes'] is None and f['sha256'] is None, 'Unexpected uncaptured source metadata')
    for m in modules.values(): link(m['context'],contexts);span(m['source'])
    for e in entities.values():
        link(e['module'],modules,True);link(e['context'],contexts,True);span(e['source'])
        require(isinstance(e.get('qualified'),str) or e.get('qualified') is None,'Invalid qualified name')
        require(not e['module'] or e['context']==modules[e['module']]['context'],'Entity context mismatch')
    # Optional canonical enrichment; original and older bundles remain valid.
    reports=s.get('boundary_resolution',{})
    require(isinstance(reports,dict),'Invalid boundary reports')
    counts, candidates, enriched = {}, set(), set()
    def boundary_key(r,mechanism,selector,binding):
        return canonical([r['context'],r['owner'],r['site'],r['from_file'],mechanism,selector,binding])
    for r in relations.values():
        link(r['context'],contexts,True);link(r['owner'],entities,True);link(r['target'],entities,True)
        link(r['from_file'],files,True);link(r['to_file'],files,True)
        require(not r['owner'] or r['context']==entities[r['owner']]['context'], 'Relationship origin differs from owner context')
        require(isinstance(r['kind'],str) and bool(r['kind']) and isinstance(r['facets'],list) and len(set(r['facets']))==len(r['facets']) and set(r['facets'])<= {'behaviour','structure','api'},'Invalid relationship facets')
        span(r['site']);span(r['target_site'])
        extra=r['evidence']
        require(isinstance(extra,dict) and isinstance(extra.get('metadata',{}),dict),'Invalid evidence metadata')
        tables={'files':files,'contexts':contexts,'modules':modules,'entities':entities}
        for ref in extra.get('references',{}).values():
            require(ref['table'] in tables,'Unknown evidence reference table')
            link(ref['id'],tables[ref['table']])
        for loc in extra.get('locations',{}).values(): span(loc)
        require(r['resolution'] in ('resolved','contract','indirect','unresolved'),'Unknown resolution category')
        source=site_file(r['site']) or (site_file(entities[r['owner']]['source']) if r['owner'] else None)
        dest=site_file(entities[r['target']]['source']) if r['target'] else site_file(r['target_site'])
        require(source==r['from_file'] and dest==r['to_file'],'File projection differs from evidence')
        metadata=extra.get('metadata',{})
        fact=metadata.get('boundary_candidate')
        if fact is not None:
            require(isinstance(fact,dict) and isinstance(fact.get('mechanism'),str) and bool(fact['mechanism'])
                    and all(fact.get(k) is None or isinstance(fact[k],str) for k in ('selector','binding'))
                    and r['site'] is not None and r['context'] is not None and source is not None,
                    'Invalid boundary candidate')
            candidates.add(boundary_key(r,fact['mechanism'],fact.get('selector'),fact.get('binding')))
        resolver=metadata.get('boundary_resolver')
        if resolver is None:
            continue
        require(isinstance(resolver,str) and resolver in reports and r['kind']==resolver,
                'Unreported boundary relationship')
        require(r['resolution'] in ('contract','indirect','unresolved') and r['context'] is not None
                and r['from_file'] is not None,'Invalid boundary relationship')
        require((r['resolution']=='contract')==(r['to_file'] is not None),
                'Boundary resolution differs from destination evidence')
        require(r['to_file'] is None or files[r['to_file']]['workspace'],
                'Boundary destination is not a workspace source')
        require(all(metadata.get(k) is None or isinstance(metadata[k],str) for k in ('selector','binding')),
                'Invalid boundary selector')
        enriched.add(boundary_key(r,resolver,metadata.get('selector'),metadata.get('binding')))
        key=(resolver,r['resolution'])
        counts[key]=counts.get(key,0)+1
    require(enriched<=candidates,'Boundary relationship lacks an original candidate')
    for name,report in reports.items():
        require(isinstance(name,str) and bool(name) and isinstance(report,dict) and
                type(report.get('version')) is int and report['version']>0,
                'Invalid boundary resolver identity')
        deps=report.get('producers')
        require(isinstance(deps,list) and bool(deps) and all(isinstance(d,str) for d in deps)
                and deps==sorted(set(deps)) and set(deps)<=producers.keys(),
                'Invalid boundary producer dependencies')
        expected={state:counts.get((name,state),0) for state in ('contract','indirect','unresolved')}
        expected['considered']=sum(expected.values())
        require(report.get('coverage')==expected,'Boundary coverage differs from records')
    for r in s['file_coverage']:
        link(r.get('module'),modules,True);link(r['context'],contexts);span(r['site'])
        require(not r.get('module') or r['context']==modules[r['module']]['context'], 'Coverage context differs from module')
        for key in ('considered','unresolved','diagnostic_count'):
            if key in r: require(type(r[key]) is int and r[key]>=0,'Invalid coverage measurement')
    for r in s['diagnostic_sites']:link(r.get('module'),modules,True);span(r['site'])


def fingerprint(snapshot):
    """Hash all canonical facts and provenance, independent of table enumeration order."""
    value = dict(snapshot)
    for key in ('contexts', 'modules', 'files', 'entities', 'relationships'):
        value[key] = sorted(snapshot[key], key=lambda row: row['id'])
    value['files'] = [dict(row,active_contexts=sorted(row['active_contexts'])) for row in value['files']]
    for key in ('file_coverage', 'diagnostic_sites', 'omitted_units'):
        value[key] = sorted(snapshot[key], key=canonical)
    # Keep the canonical JSON byte stream while avoiding a full serialized copy.
    h = hashlib.sha256(b'{')
    for index, (key, entry) in enumerate(sorted(value.items())):
        if index:
            h.update(b',')
        h.update(canonical(key).encode('utf-8') + b':')
        if isinstance(entry, list):
            h.update(b'[')
            for offset, row in enumerate(entry):
                if offset:
                    h.update(b',')
                h.update(canonical(row).encode('utf-8'))
            h.update(b']')
        else:
            h.update(canonical(entry).encode('utf-8'))
    h.update(b'}')
    return h.hexdigest()


def load_bundle(directory):
    """Validate the immutable semantic authority and its captured source bytes."""
    directory = Path(directory)
    snapshot = json.loads((directory/'snapshot.json').read_text(encoding='utf-8'))
    verify_snapshot(snapshot)
    paths = {}
    for f in snapshot['files']:
        if f['workspace'] and f['available']:
            p = directory/'sources'/f['id']
            require(p.is_file() and not p.is_symlink(), 'Missing captured source: '+f['path'])
            data = p.read_bytes()
            require(len(data)==f['bytes'] and hashlib.sha256(data).hexdigest()==f['sha256'],
                    'Changed captured source: '+f['path'])
            paths[f['id']] = p
    return snapshot, paths
