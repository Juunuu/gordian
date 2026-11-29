"""Validate and normalize compiler/HIR evidence, and serialize canonical facts."""
from pathlib import Path
from collections import Counter
import functools
import hashlib
import json
import os
from capture import require, MapError, cfg_key, PIN, HOST


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2)+'\n', encoding='utf-8')


def absolute(path):
    return str(Path(path).resolve())


def inside(path, root):
    try:
        return Path(path).relative_to(root)
    except ValueError:
        return None


class Snapshot:
    def __init__(self, root, metadata, units, omitted, facts, selection):
        self.root = Path(root).resolve()
        self.metadata, self.units, self.omitted, self.selection = metadata, units, omitted, selection
        self.crates = {}
        self.unit_by_hir = {}
        self.contexts, self.modules, self.entities, self.files = {}, {}, {}, {}
        self.entity_ids, self.entity_owners, self.module_ids, self.module_owners = {}, {}, {}, {}
        self.wire_files, self.wire_modules, self.wire_entities = {}, {}, {}
        self.context_by_hir = {}
        self.physical_files = {}
        self.relationships = {}
        self.diagnostics = Counter()
        self.file_coverage = []
        self.diagnostic_sites = []
        self.external_context_keys = {}
        self.coverage = Counter()
        self.path_by_id = {}
        self.member_roots = {Path(p['manifest_path']).resolve().parent for p in metadata['packages'] if p['id'] in metadata['workspace_members']}
        self.packages = sorted([(Path(p['manifest_path']).resolve().parent,p) for p in metadata['packages']], key=lambda x: -len(x[0].parts))
        self.out_dirs = {}
        self.facts = facts
        self.logical = functools.lru_cache(None)(self.logical)
        self.match_units()
        self.inventory()

    def match_units(self):
        ended = False
        for row in self.facts:
            require(not ended, 'Unexpected record after end of semantic stream')
            kind = row['kind']
            if kind == 'end': ended = True
            if kind in ('file_def','module_def','entity_def'):
                table = {'file_def':self.wire_files,'module_def':self.wire_modules,'entity_def':self.wire_entities}[kind]
                i = row['id']
                require(type(i) is int and i >= 0 and i not in table, 'Invalid or duplicate extraction ID')
                table[i] = row['path'] if kind == 'file_def' else row
            if kind == 'crate':
                c=row['context']; k=c['hir_id']
                require(k not in self.crates,'Duplicate semantic crate record')
                self.crates[k]=row
        require(ended, "Incomplete semantic stream")
        # A dedicated upstream command-scoped identity prevents same-root units from collapsing.
        # Independently verify the loaded identity, cfg and dependency edges against the capture.
        claimed={}
        for k,row in self.crates.items():
            c=row['context']; i=c.get('unit')
            if i is None: continue
            require(type(i) is int and 0<=i<len(self.units), 'Invalid HIR compilation unit index')
            require(i not in claimed, 'Duplicate HIR compilation unit index')
            claimed[i]=k; self.unit_by_hir[k]=i
        require(len(claimed)==len(self.units), 'Not every captured unit survived semantic loading')
        for i,k in claimed.items():
            u=self.units[i]; row=self.crates[k]; c=row['context']
            require(absolute(u['root'])==absolute(c['root']), 'HIR unit source root differs from Cargo')
            require(cfg_key(u['cfg'])==cfg_key(c['cfg_atoms']), 'HIR unit cfg differs from Cargo')
            wanted=sorted((d['name'],d['crate']) for d in u['deps'])
            observed=sorted((d['alias'],self.unit_by_hir[d['hir_id']]) for d in row['dependencies'] if d['hir_id'] in self.unit_by_hir)
            require(wanted==observed,'HIR extern edges differ from Cargo')
        # Compute stable context identities from logical roots and observed dependency topology.
        @functools.lru_cache(None)
        def stable(i):
            u=self.units[i]
            info=dict(package=u['package'],version=u['version'],root=self.logical(u['root']),target_name=u['target_name'],
                      target_kind=u['target_kind'],edition=u['edition'],target=u['target'],test=u['test'],host_unit=u['host_unit'],
                      member=u['member'],crate_types=u.get("crate_types",[]),emit=u.get("emit",[]),cfg=list(cfg_key(u['cfg'])),deps=sorted((d['name'],stable(d['crate'])) for d in u['deps']))
            ident=digest(info); require(ident not in self.contexts,"Distinct captured units share normalized identity; unsupported environment-only or codegen-only distinction")
            self.contexts[ident]=dict(id=ident,**info)
            return ident
        self.stable_unit=stable
        for i,u in enumerate(self.units):
            ident=stable(i)
            if out:=u['env'].get('OUT_DIR'):
                self.out_dirs.setdefault(absolute(out),[]).append(ident)
        self.generated_members={digest(sorted(set(ids)))[:20] for ids in self.out_dirs.values()
                                if any(self.contexts[i]['member'] for i in ids)}
        self.out_dirs={d:digest(sorted(set(ids)))[:20] for d,ids in self.out_dirs.items()}
        self.logical.cache_clear()

    def logical(self, path):
        path=Path(path).resolve()
        for d,ident in self.out_dirs.items():
            if (r:=inside(path,d)) is not None:
                return 'generated/'+ident+'/'+r.as_posix()
        for directory,pkg in self.packages:
            if (r:=inside(path,directory)) is not None:
                if directory in self.member_roots:
                    if (rr:=inside(path,self.root)) is not None: return 'workspace/'+rr.as_posix()
                    return 'member/'+pkg['name']+'-'+digest([pkg['name'],pkg['version'],pkg.get('source')])[:12]+'/'+r.as_posix()
                # Cargo source IDs differentiate registry/git packages. Local path dependencies outside the workspace are explicit.
                return 'dependency/'+pkg['name']+'-'+pkg['version']+'-'+digest(pkg.get('source') or str(directory))[:12]+'/'+r.as_posix()
        if (r:=inside(path,self.root)) is not None:
            return 'workspace/'+r.as_posix()
        parts=path.parts
        marker=('lib','rustlib','src','rust','library')
        for i in range(len(parts)-len(marker)+1):
            if parts[i:i+len(marker)]==marker:
                return 'sysroot/'+'/'.join(parts[i+len(marker):])
        return 'external/'+str(path).lstrip('/')

    def file(self,path):
        if type(path) is int:
            require(path in self.wire_files, 'Unknown extracted file ID')
            path=self.wire_files[path]
        require(isinstance(path,(str,Path)), 'Invalid source path')
        key=str(path)
        if key in self.physical_files: return self.physical_files[key]
        real=Path(path).resolve(); logical=self.logical(real); ident=digest(logical)
        old=self.path_by_id.get(ident)
        require(old is None or old==real, f'Physical file identity collision: {logical}')
        self.path_by_id[ident]=real
        self.physical_files[key]=ident
        if ident not in self.files:
            exists=real.is_file()
            generated=logical.startswith('generated/')
            member=logical.startswith(('workspace/','member/')) or (generated and logical.split('/')[1] in self.generated_members)
            data=real.read_bytes() if exists and member else None
            self.files[ident]=dict(id=ident,path=logical,workspace=member,generated=generated,
                available=exists,sha256=hashlib.sha256(data).hexdigest() if data is not None else None,
                bytes=len(data) if data is not None else None, inventoried=False,active_contexts=[],referenced=False)
        return ident

    def membership(self,span,context):
        # Only explicit module/item traversal establishes membership. Macro invocation sites
        # are provenance, not the physical definition of generated syntax.
        if span and context:
            f=span.get('file') or span.get('included_file')
            if f and context not in self.files[f]['active_contexts']:
                self.files[f]['active_contexts'].append(context)

    def inventory(self):
        # Cargo package membership is distinct from physical inventory. Do not crawl dependency/target trees.
        for directory in sorted(self.member_roots):
            for here,dirs,files in os.walk(directory,followlinks=False):
                dirs[:]=sorted(d for d in dirs if d not in ('.git','target','.build','.obsidian') and not (Path(here)/d).is_symlink()
                               and not any(Path(here)/d==p for p,pkg in self.packages if p not in self.member_roots))
                for name in sorted(files):
                    path=Path(here)/name
                    if path.suffix=='.rs' and not path.is_symlink(): self.files[self.file(path)]['inventoried']=True

    def context(self, k):
        require(type(k) is int, 'Invalid context reference')
        if k in self.unit_by_hir: return self.stable_unit(self.unit_by_hir[k])
        if k in self.context_by_hir: return self.context_by_hir[k]
        # Noncaptured contexts are expected only for sysroot. Never label them Cargo-exact.
        require(k in self.crates,'Unknown HIR context')
        row=self.crates[k]['context']; info=dict(root=self.logical(row['root']),cfg=list(cfg_key(row['cfg_atoms'])),member=False,model='upstream-sysroot')
        ident=digest(info); require(self.external_context_keys.setdefault(ident,k)==k,"Distinct upstream sysroot contexts share normalized identity")
        self.contexts[ident]=dict(id=ident,**info); self.context_by_hir[k]=ident; return ident

    def span(self,s):
        if not s: return None
        if 'file' in s:
            f=self.file(s['file']); a,b=s['bytes']
            require(isinstance(a,int) and isinstance(b,int) and 0<=a<=b,'Invalid source range')
            size=self.files[f]['bytes']
            require(size is None or b<=size,f'Source span exceeds file: {self.files[f]["path"]}')
            return dict(file=f,bytes=[a,b])
        require('expansion_bytes' in s and 'invocation' in s,'Unrecognized provenance record')
        a,b=s['expansion_bytes'];require(0<=a<=b,'Invalid expansion range')
        return dict(expansion_bytes=[a,b],invocation=self.span(s['invocation']),
                    rooted_mapping=self.span(s.get('rooted_mapping')),
                    included_file=self.file(s['included_file']) if s.get('included_file') is not None else None,
                    expansion_kind=s.get('expansion_kind'))

    def module(self,k):
        if k is None: return None
        require(type(k) is int and k in self.wire_modules,'Unknown module ID')
        if k in self.module_ids: return self.module_ids[k]
        m=self.wire_modules[k]
        context=self.context(m['crate']); source=self.span(m.get('module_source'))
        info=dict(context=context,path=m['module'],source=source)
        ident=digest(info)
        require(self.module_owners.setdefault(ident,k)==k,'Distinct semantic modules have indistinguishable identity')
        self.module_ids[k]=ident
        self.modules[ident]=dict(id=ident,**info);return ident

    def entity(self,k):
        if k is None: return None
        require(type(k) is int and k in self.wire_entities,'Unknown entity ID')
        if k in self.entity_ids: return self.entity_ids[k]
        d=self.wire_entities[k]
        module=self.module(d.get('context')); context=self.modules[module]['context'] if module else None
        info=dict(module=module,context=context,kind=d['entity_kind'],name=d.get('name'),source=self.span(d.get('source')))
        ident=digest(info)
        require(self.entity_owners.setdefault(ident,k)==k,'Distinct semantic entities have indistinguishable identity')
        self.entity_ids[k]=ident
        self.entities[ident]=dict(id=ident,**info);return ident

    @staticmethod
    def site_file(span):
        # Expansion ranges are not literal source ranges. For includes retain the generated file;
        # otherwise use the invocation file for architecture. Rooted token maps stay in evidence.
        if not span: return None
        return span.get('file') or span.get('included_file') or Snapshot.site_file(span.get('invocation'))

    def relation(self,kind,context,site,target=None,owner=None,resolution='resolved',target_site=None,extra=None):
        source_file=self.site_file(site)
        if not source_file and owner:
            # No concrete occurrence span: declaration-level semantic evidence only.
            source_file=self.site_file(self.entities[owner]['source'])
        dest=self.site_file(self.entities[target]['source']) if target else self.site_file(target_site)
        if dest: self.files[dest]['referenced']=True
        if target and not dest: self.coverage['destination_without_source']+=1
        if not source_file: self.coverage['origin_without_source']+=1
        info=dict(kind=kind,context=context,owner=owner,target=target,site=site,target_site=target_site,
                  from_file=source_file,to_file=dest,resolution=resolution,evidence=extra or {})
        key=digest(info); self.relationships[key]=dict(id=key,**info)

    def convert(self):
        for row in self.facts:
            kind=row['kind']; self.coverage['raw_'+kind]+=1
            if kind=='config':
                if not row.get('proc_macro_server') and any(u.get('proc') for u in self.units):
                    raise MapError('Proc macro server unavailable for captured proc-macro units')
                continue
            if kind in ('crate','file_def','module_def','entity_def','end'): continue
            if kind=='item':
                entity=self.entities[self.entity(row['owner'])]
                self.membership(entity['source'],entity['context'])
                continue
            if kind=='module':
                module=self.module(row['context']);ctx=self.modules[module]['context']
                target=self.span(row['source'])
                self.membership(target,ctx)
                if row.get('declaration'): self.relation('declares_module',ctx,self.span(row['declaration']),target_site=target,extra={'module':module})
                continue
            if kind=='reference_coverage':
                self.coverage['reference_sites_considered']+=row['considered'];self.coverage['reference_sites_unresolved']+=row['unresolved']
                self.diagnostics['semantic_diagnostics']+=row['other_diagnostics'];self.diagnostics['macro_errors']+=row['macro_errors']
                m=self.module(row['context']);ctx=self.modules[m]['context'];site=self.span(row['source'])
                self.file_coverage.append(dict(module=m,context=ctx,site=site,considered=row['considered'],unresolved=row['unresolved'],other_diagnostics=row['other_diagnostics'],macro_errors=row['macro_errors']));continue
            if kind=='body':
                self.diagnostics['lowering_diagnostics']+=row['lowering_diagnostics'];self.diagnostics['inference_diagnostics']+=row['inference_diagnostics'];continue
            if kind.endswith('_diagnostic'):
                self.diagnostics[kind]+=1
                if kind=='parse_diagnostic':
                    m=self.module(row['context']);ctx=self.modules[m]['context'];self.diagnostic_sites.append(dict(kind=kind,module=m,site=self.span(row['site']),message=row['message']))
                continue
            if kind in ('reference','implements','import','macro'):
                m=row['context']; owner=self.entity(m['owner']) if isinstance(m,dict) else None
                module=self.entities[owner]['module'] if owner else self.module(m);ctx=self.modules[module]['context']
                site=self.span(row['site'])
                if kind=='macro':
                    target_site=self.span(row['target'])
                    self.relation('expands_macro',ctx,site,owner=owner,target_site=target_site,extra={'defining_context':self.context(row['defining_crate'])})
                    if row.get('included_file') is not None:
                        f=self.file(row['included_file'])
                        self.membership({'file':f},ctx)
                        self.relation('includes_source',ctx,site,owner=owner,target_site={'file':f,'bytes':None})
                else:
                    for d in row.get('targets',[row.get('target')]):
                        self.relation(row.get('role',kind),ctx,site,target=self.entity(d),owner=owner)
                continue
            if kind in ('relation','signature_type','structural_type'):
                owner=self.entity(row['owner']); ctx=self.entities[owner]['context']
                site=self.span(row.get('site'))
                if kind!='relation':
                    self.relation('type',ctx,site or self.entities[owner]['source'],owner=owner,target=self.entity(row['target']),extra={'site_precision':'declaration','role':row.get('role',row.get('position'))})
                    continue
                f=row['fact']; rel=f['relation']; resolution=f.get('resolution','unresolved_or_unsupported');target=self.entity(f.get('target'))
                if rel=='closure_definition': continue
                if target:
                    state='contract' if resolution=='trait_declaration_or_default' else 'resolved'
                    if rel=='operator': rel='operator_method' # semantic association, not runtime dispatch proof
                else:
                    state='indirect' if resolution in ('closure','function_pointer','call_trait') else 'unresolved'
                contract=self.entity(f.get('trait_contract'))
                self.relation(rel,ctx,site,owner=owner,target=target,resolution=state,extra={'classification':resolution,'trait_contract':contract,'closure':self.span(row.get('closure'))})
                if contract and contract!=target:
                    self.relation('trait_contract',ctx,site,owner=owner,target=contract,resolution='contract')
                continue
            raise MapError(f'Unknown extractor fact kind: {kind}')
        # Validate even unreferenced table entries.
        for k in self.wire_modules: self.module(k)
        for k in self.wire_entities: self.entity(k)
        for k in self.wire_files: self.file(k)
        self.coverage.update(Counter('resolution_'+r['resolution'] for r in self.relationships.values()))
        for f in self.files.values(): f['active_contexts'].sort()
        self.coverage['workspace_files']=sum(f['workspace'] for f in self.files.values())
        self.coverage['active_workspace_files']=sum(f['workspace'] and bool(f['active_contexts']) for f in self.files.values())
        # Never advertise exhaustive dependency coverage merely because Cargo and HIR loaded.
        limits=['Native Linux x86-64 only; exact captured project units, approximate upstream sysroot.',
                'Static semantic relationships, not runtime data-flow or reachability.',
                'General references cover checked-in active syntax; expansion bodies covered primarily by lowered invocation extraction.',
                'Missing relationships are not proof of independence; no measured real-world recall.',
                'Some imports/globs, implicit operations, block-local declarations and expansion references may not be enumerated.',
                'HIR diagnostics and source-less entities can limit coverage.']
        omitted=[{'package':u['package'],'root':self.logical(u['root']),'reason':u['reason']} for u in self.omitted]
        result=dict(schema=2,engine_revision=PIN,selection=self.selection,status='degraded_static' if self.omitted or self.diagnostics.get('macro_errors') or self.diagnostics.get('parse_diagnostic') else 'partial_static',limitations=limits,omitted_units=omitted,
                    coverage=dict(self.coverage),diagnostics=dict(self.diagnostics),file_coverage=sorted(self.file_coverage,key=canonical),diagnostic_sites=sorted(self.diagnostic_sites,key=canonical),
                    contexts=sorted(self.contexts.values(),key=lambda x:x['id']),modules=sorted(self.modules.values(),key=lambda x:x['id']),
                    files=sorted(self.files.values(),key=lambda x:x['id']),entities=sorted(self.entities.values(),key=lambda x:x['id']),
                    relationships=sorted(self.relationships.values(),key=lambda x:x['id']))
        return result


def verify_snapshot(s):
    """Check serialized IDs and referential integrity at the external boundary.

    This cannot establish semantic truth independently of the captured engine.
    """
    require(s.get('schema')==2,'Unsupported snapshot schema')
    def table(name, key):
        result={}
        for row in s[name]:
            ident=row['id']
            require(isinstance(ident,str) and len(ident)==64 and all(c in '0123456789abcdef' for c in ident),f'Invalid {name} ID')
            require(ident==digest(key(row)) and ident not in result,f'Invalid or duplicate {name} identity')
            result[ident]=row
        return result
    def descriptor(row): return {k:v for k,v in row.items() if k!='id'}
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
            a,b=site['expansion_bytes']; require(type(a) is int and type(b) is int and 0<=a<=b,'Invalid expansion span')
            span(site['invocation']);span(site['rooted_mapping']);link(site['included_file'],files,True)
    for c in contexts.values():
        for _,dep in c.get('deps',[]): link(dep,contexts)
    for f in files.values():
        require(all(p not in ('','.','..') for p in f['path'].split('/')),'Invalid logical source path')
        for c in f['active_contexts']:link(c,contexts)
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
        require(e['context']==(modules[e['module']]['context'] if e['module'] else None),'Entity context mismatch')
    for r in relations.values():
        link(r['context'],contexts,True);link(r['owner'],entities,True);link(r['target'],entities,True)
        link(r['from_file'],files,True);link(r['to_file'],files,True)
        require(not r['owner'] or r['context']==entities[r['owner']]['context'], 'Relationship origin differs from owner context')
        span(r['site']);span(r['target_site'])
        extra=r['evidence'];span(extra.get('closure'))
        link(extra.get('trait_contract'),entities,True);link(extra.get('defining_context'),contexts,True);link(extra.get('module'),modules,True)
        require(r['resolution'] in ('resolved','contract','indirect','unresolved'),'Unknown resolution category')
        source=Snapshot.site_file(r['site']) or (Snapshot.site_file(entities[r['owner']]['source']) if r['owner'] else None)
        dest=Snapshot.site_file(entities[r['target']]['source']) if r['target'] else Snapshot.site_file(r['target_site'])
        require(source==r['from_file'] and dest==r['to_file'],'File projection differs from evidence')
    for r in s['file_coverage']:
        link(r['module'],modules);link(r['context'],contexts);span(r['site'])
        require(r['context']==modules[r['module']]['context'], 'Coverage context differs from module')
    for r in s['diagnostic_sites']:link(r['module'],modules);span(r['site'])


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
