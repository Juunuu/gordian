"""Enrich a composed observation using only verified, captured evidence."""
from collections import Counter
from pathlib import PurePosixPath
from snapshot import digest, load_bundle, verify_snapshot, write_json

from . import tauri, subprocess


class Observation:
    def __init__(self, snapshot, paths):
        self.files = {r['id']:r for r in snapshot['files']}
        self.by_path = {r['path']:r for r in snapshot['files'] if r['workspace'] and r['available']}
        self.contexts = {r['id']:r for r in snapshot['contexts']}
        self.entities = {r['id']:r for r in snapshot['entities']}
        self.relationships = snapshot['relationships']
        self.paths = paths
        self.cache = {}

    def literal(self, site):
        # Never interpret expansion coordinates as physical source offsets.
        while site and 'file' not in site:
            site = site.get('mapping')
        if site and site.get('bytes') is not None and site['file'] in self.paths:
            return site
        return None

    def source(self, file):
        if file not in self.cache:
            self.cache[file] = self.paths[file].read_bytes()
        return self.cache[file]

    def text(self, site):
        site = self.literal(site)
        if site is None:
            return None
        a,b = site['bytes']
        try:
            return self.source(site['file'])[a:b].decode('utf-8')
        except UnicodeDecodeError:
            return None

    def producer(self, context):
        return self.contexts.get(context, {}).get('producer')

    def workspace_origin(self, row, producer):
        return (self.producer(row['context']) == producer
                and row['from_file'] in self.paths
                and self.contexts[row['context']]['member'])


def reference(table, ident):
    return {'table':table,'id':ident}


def resolve(snapshot, paths):
    """Return enriched canonical facts; leave original producer bundles unchanged."""
    if 'boundary_resolution' in snapshot or len(snapshot['producers']) < 2:
        return snapshot
    observation = Observation(snapshot, paths)
    reports, additions = {}, {}
    for resolver in (tauri, subprocess):
        if not resolver.applicable(snapshot['producers']):
            continue
        records = resolver.resolve(observation)
        counts = Counter()
        for origin, fact, target, target_site, evidence in records:
            meta = dict(evidence.pop('metadata', {}), resolver=resolver.NAME,
                        selector=fact.get('selector'), binding=fact.get('binding'))
            references = evidence.setdefault('references', {})
            locations = evidence.setdefault('locations', {})
            if origin['target']:
                references['origin_api'] = reference('entities', origin['target'])
            locations.update(origin['evidence'].get('locations', {}))
            if target:
                dest = observation.literal(observation.entities[target]['source'])
                # The entity's own attribution is authoritative.
                from snapshot import site_file
                to_file = site_file(observation.entities[target]['source'])
            else:
                dest = target_site
                to_file = dest['file'] if dest else None
            state = 'contract' if to_file else 'indirect' if fact.get('selector') is None else 'unresolved'
            row = dict(kind=resolver.NAME, facets=resolver.FACETS, context=origin['context'],
                       owner=origin['owner'], target=target, site=origin['site'], target_site=dest,
                       from_file=origin['from_file'], to_file=to_file, resolution=state,
                       evidence=dict(evidence, metadata=meta))
            ident = digest(row)
            if ident not in additions:
                additions[ident] = dict(row,id=ident)
                counts[state] += 1
        reports[resolver.NAME] = dict(version=resolver.VERSION,
            producers=sorted(resolver.PRODUCERS & snapshot['producers'].keys()),
            coverage=dict(considered=sum(counts.values()), contract=counts['contract'],
                          indirect=counts['indirect'], unresolved=counts['unresolved']))
    if not reports:
        return snapshot
    relationships = sorted([*snapshot['relationships'], *additions.values()], key=lambda r:r['id'])
    referenced = {r['to_file'] for r in additions.values() if r['to_file']}
    counts = Counter(r['resolution'] for r in relationships)
    coverage = dict(snapshot['coverage'])
    for state in ('resolved','contract','indirect','unresolved'):
        if 'resolution_'+state in coverage or counts[state]:
            coverage['resolution_'+state] = counts[state]
    return dict(snapshot, relationships=relationships, coverage=coverage,
                files=[dict(f,referenced=True) if f['id'] in referenced else f for f in snapshot['files']],
                boundary_resolution=reports,
                limitations=sorted(set(snapshot['limitations']) | {
                    'Boundary contracts are static, limited to supported integration forms; dynamic dispatch and unobserved registrations are not proof of independence.',
                    'Tauri resolves direct same-module commands in conventional src-tauri applications; injected invoke defaults are conditional contracts.',
                    'Subprocess resolution covers explicit captured script paths, not executable lookup, shell commands or dynamic argument construction.'}))


def resolve_bundle(bundle):
    snapshot, paths = load_bundle(bundle)
    enriched = resolve(snapshot, paths)
    if enriched is not snapshot:
        verify_snapshot(enriched)
        write_json(bundle/'snapshot.json', enriched)
