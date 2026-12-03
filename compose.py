"""Compose verified observations, never derived graphs or inferred semantics."""
from collections import Counter
import json
from pathlib import Path
import shutil

from common import require
from snapshot import canonical, load_bundle, verify_snapshot, write_json


def union_roles(a, b):
    return {k: sorted(set(a.get(k, ())) | set(b.get(k, ())))
            for k in sorted(a.keys() | b.keys())}


def merge_file(a, b):
    # File IDs are logical paths, not observation-context IDs. All immutable
    # metadata must agree; membership and incidence are independent observations.
    mutable = {'active_contexts', 'roles', 'context_roles', 'inventoried', 'referenced'}
    require({k:v for k,v in a.items() if k not in mutable} ==
            {k:v for k,v in b.items() if k not in mutable},
            'Conflicting source descriptors: '+a['path'])
    result = dict(a, active_contexts=sorted(set(a['active_contexts']) | set(b['active_contexts'])),
                  roles=union_roles(a['roles'], b['roles']),
                  inventoried=a['inventoried'] or b['inventoried'],
                  referenced=a['referenced'] or b['referenced'])
    ar, br = a.get('context_roles', {}), b.get('context_roles', {})
    if 'context_roles' in a or 'context_roles' in b:
        result['context_roles'] = {k:union_roles(ar.get(k, {}), br.get(k, {}))
                                   for k in sorted(ar.keys() | br.keys())}
    return result


def compose_bundles(bundles, output):
    """Write one canonical bundle from named, single-producer input bundles.

    Names identify capture scopes, not files or semantic entities. Inputs must
    already use a common logical workspace root. This does not rebase identities.
    Output must be private staging space; the caller owns atomic publication.
    """
    require(bool(bundles), 'No observation bundles to compose')
    require(len({k for k,_ in bundles}) == len(bundles), 'Duplicate capture scope')
    tables = {k:{} for k in ('contexts','modules','files','entities','relationships')}
    lists = {k:{} for k in ('file_coverage','diagnostic_sites','omitted_units')}
    producers, reports, selections, sources, inputs, timings = {}, {}, {}, {}, {}, {}
    coverage, diagnostics = Counter(), Counter()
    limitations, revisions, dirty = set(), set(), []
    complete_inputs = True
    degraded = False
    for key, directory in sorted(bundles):
        require(isinstance(key, str) and bool(key), 'Invalid capture name')
        snapshot, paths = load_bundle(directory)
        require(len(snapshot['producers']) == 1, 'Compose independent single-producer bundles')
        name, descriptor = next(iter(snapshot['producers'].items()))
        require('captures' not in descriptor, 'Compose original producer bundles, not composed bundles')
        require(producers.setdefault(name, descriptor) == descriptor,
                'Conflicting producer descriptors: '+name)
        report = {k:snapshot[k] for k in
                  ('selection','status','coverage','diagnostics','limitations')}
        report['omitted_units'] = sorted(snapshot['omitted_units'],key=canonical)
        reports.setdefault(name, {})[key] = report
        selections[key] = snapshot['selection']
        degraded |= snapshot['status'] == 'degraded_static'
        limitations.update(f'{key}: {line}' for line in snapshot['limitations'])
        for counter, field in ((coverage,'coverage'), (diagnostics,'diagnostics')):
            for k,v in snapshot[field].items():
                require(type(v) is int and v >= 0, 'Invalid capture counter: '+k)
                counter[k] += v
        for table, rows in tables.items():
            for row in snapshot[table]:
                i = row['id']
                if i not in rows:
                    rows[i] = dict(row,active_contexts=sorted(row['active_contexts'])) if table=='files' else row
                elif table == 'files':
                    rows[i] = merge_file(rows[i], row)
                else:
                    require(rows[i] == row, 'Conflicting canonical '+table+' identity: '+i)
        for table, rows in lists.items():
            for row in snapshot[table]:
                # Omitted scopes are producer-defined and must not collapse
                # across captures even if their descriptions are identical.
                entry = {'capture':key,'scope':row} if table == 'omitted_units' else row
                rows[canonical(entry)] = entry
        for i, path in paths.items():
            sources.setdefault(i, path)
        provenance = snapshot.get('provenance') or {}
        if provenance.get('revision') is not None:
            revisions.add(provenance['revision'])
        dirty.append(provenance.get('dirty'))
        complete_inputs &= isinstance(provenance.get('inputs'), dict)
        for path, digest in (provenance.get('inputs') or {}).items():
            inputs[canonical([key,path])] = digest
        run = Path(directory)/'run.json'
        if run.is_file():
            timings[key] = json.loads(run.read_text(encoding='utf-8'))
    require(len(revisions) <= 1, 'Captures disagree on repository revision')
    # Report counts per capture, but count distinct canonical relationship
    # records once. Native counters retain their original per-capture values.
    counts = Counter(r['resolution'] for r in tables['relationships'].values())
    for state in ('resolved','contract','indirect','unresolved'):
        field = 'resolution_'+state
        if field in coverage or state == 'unresolved':
            coverage[field] = counts[state]
    for field, active in (('workspace_files',False),('active_workspace_files',True)):
        if field in coverage:
            coverage[field] = sum(f['workspace'] and (not active or bool(f['active_contexts']))
                                  for f in tables['files'].values())
    provenance = dict(revision=next(iter(revisions),None),
                      dirty=True if True in dirty else False if all(d is False for d in dirty) else None)
    if complete_inputs:
        provenance['inputs'] = inputs
    snapshot = dict(schema=3, producers={k:dict(v,captures=reports[k]) for k,v in producers.items()},
                    selection={'captures':selections}, status='degraded_static' if degraded else 'partial_static',
                    limitations=sorted(limitations), coverage=dict(coverage), diagnostics=dict(diagnostics),
                    provenance=provenance,
                    **{k:[v[i] for i in sorted(v)] for k,v in tables.items()},
                    **{k:[v[i] for i in sorted(v)] for k,v in lists.items()})
    verify_snapshot(snapshot)
    output = Path(output)
    output.mkdir()
    (output/'sources').mkdir()
    for i,path in sorted(sources.items()):
        shutil.copyfile(path, output/'sources'/i)
    write_json(output/'snapshot.json', snapshot)
    if timings:
        write_json(output/'run.json', {'captures':timings})
    load_bundle(output)
