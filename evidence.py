"""Transient references into the canonical snapshot; no additional semantic authority."""
from collections import Counter, defaultdict
from functools import cached_property
from bisect import bisect_left
import re
from capture import require
from snapshot import Snapshot


class Evidence:
    def __init__(self, snapshot, paths=None):
        self.snapshot = snapshot
        self.paths = paths or {}
        self._source = {}
        self._newlines = {}
        self._loc = {}

    @cached_property
    def files(self): return {r['id']: r for r in self.snapshot['files']}

    @cached_property
    def entities(self): return {r['id']: r for r in self.snapshot['entities']}

    @cached_property
    def modules(self): return {r['id']: r for r in self.snapshot['modules']}

    @cached_property
    def contexts(self): return {r['id']: r for r in self.snapshot['contexts']}

    @cached_property
    def relations(self): return {r['id']: r for r in self.snapshot['relationships']}

    @cached_property
    def by_file(self):
        index = defaultdict(list)
        for r in self.snapshot['relationships']:
            for i in {r['from_file'], r['to_file']} - {None}:
                index[i].append(r)
        return index

    @cached_property
    def by_entity(self):
        index = defaultdict(list)
        for r in self.snapshot['relationships']:
            for i in {r['owner'], r['target']} - {None}:
                index[i].append(r)
        return index

    @cached_property
    def entities_by_file(self):
        index = defaultdict(list)
        for e in self.entities.values():
            index[Snapshot.site_file(e['source'])].append(e)
        return index

    @cached_property
    def coverage(self):
        index=defaultdict(lambda:defaultdict(Counter))
        for row in self.snapshot['file_coverage']:
            i=Snapshot.site_file(row['site']); counts=index[i][row['context']]
            counts.update({k:row[k] for k in ('considered','unresolved','other_diagnostics','macro_errors')})
            counts['records']+=1
        return index

    def touching(self, members, entity=None):
        if entity is not None:
            return sorted(self.by_entity.get(entity, ()), key=lambda r:r['id'])
        rows = {r['id']:r for i in members for r in self.by_file.get(i, ())}
        return [rows[i] for i in sorted(rows)]

    def source(self, i, *, cache=True):
        if i in self._source: return self._source[i]
        data=self.paths[i].read_bytes()
        if cache:self._source[i]=data
        return data

    def loc(self, i):
        if i not in self._loc:
            data = self._source[i] if i in self._source else self.paths[i].read_bytes()
            self._loc[i] = data.count(b'\n') + bool(data and not data.endswith(b'\n'))
        return self._loc[i]

    def path(self, i):
        return self.files[i]['path'].removeprefix('workspace/') if i is not None else '?'

    def literal(self, site):
        """Return a captured literal span, never treat expansion offsets as source offsets."""
        if not site: return None
        if 'file' in site: return site if site['bytes'] is not None else None
        return self.literal(site.get('rooted_mapping'))

    def lines(self, site):
        i = site['file']; a,b = site['bytes']
        require(i in self.paths, 'Source unavailable: '+self.path(i))
        if i not in self._newlines:
            data=self.source(i,cache=False)
            self._newlines[i]=(len(data),[m.start() for m in re.finditer(b'\n',data)])
        length,nl=self._newlines[i]
        require(0 <= a <= b <= length, 'Invalid captured source range')
        return bisect_left(nl,a)+1, bisect_left(nl,max(a,b-1))+1

    def where(self, site, *, compact=True):
        if not site: return 'no captured span'
        if 'file' not in site:
            mapped=site.get('rooted_mapping')
            return ('mapped expansion: '+self.where(mapped,compact=compact) if mapped else
                    'expansion invocation: '+self.where(site.get('invocation'),compact=compact))
        i=site['file']; name=self.path(i) if compact else self.files[i]['path']
        if site['bytes'] is None: return name+' (file-level)'
        a,b=site['bytes']
        if i not in self.paths: return f'{name}:bytes {a}–{b} (source unavailable)'
        first,last=self.lines(site)
        return name+(':' if compact else ', line ')+str(first)+(f'–{last}' if last!=first else '')

    def qualified(self, e):
        m=self.modules.get(e['module'], {})
        path=list(m.get('path',[])); name=e['name'] or '<unnamed>'
        if e['kind']=='module' and path and path[-1]==name: return '::'.join(path)
        return '::'.join([*path,name])

    def resolve_file(self, query):
        q=query.replace('\\','/').removeprefix('./')
        files=[f for f in self.files.values() if f['workspace']]
        exact=[f for f in files if q in (f['id'],f['path'],self.path(f['id']))]
        matches=exact or [f for f in files if self.path(f['id']).endswith('/'+q)]
        require(len(matches)==1, 'File selector must match exactly one workspace file: '+q+'; matches: '+', '.join(sorted(f['path'] for f in matches)[:8]))
        return matches[0]['id']

    def resolve_entity(self, query, members=None):
        candidates=[e for e in self.entities.values() if Snapshot.site_file(e['source']) in self.files and self.files[Snapshot.site_file(e['source'])]['workspace'] and (members is None or Snapshot.site_file(e['source']) in members)]
        exact=[e for e in candidates if e['id']==query]
        matches=exact or [e for e in candidates if query in (e['name'],self.qualified(e)) or (len(query)>=12 and e['id'].startswith(query))]
        require(len(matches)==1, 'Symbol selector must match exactly one entity: '+query+'; matches: '+', '.join(self.qualified(e)+' '+e['id'] for e in sorted(matches,key=lambda e:e['id'])[:6]))
        return matches[0]


def edge_indexes(graph):
    edges={}; incoming=defaultdict(list); outgoing=defaultdict(list)
    for e in graph['edges']:
        a,b=e['source'],e['target']; edges[a,b]=e
        incoming[b].append(e); outgoing[a].append(e)
    return edges,incoming,outgoing
