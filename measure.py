"""Indexed, occurrence-backed measurements of any file set in one projection.

The index is transient; no semantic records or independent graph are persisted.
"""
from collections import Counter, defaultdict
from common import require
from graph import selected_contexts
from evidence import Evidence, edge_indexes


def prepare(snapshot, graph, paths, evidence=None):
    evidence = evidence or Evidence(snapshot, paths)
    contexts = set(selected_contexts(snapshot, graph))
    coverage={i:{c:counts for c,counts in per_context.items() if c in contexts}
              for i,per_context in evidence.coverage.items() if i in graph['nodes']}
    loc = {}
    for i in sorted(graph['nodes'].keys() & paths.keys()):
        loc[i] = evidence.loc(i)
    edges, _, _ = edge_indexes(graph)
    incident, neighbours = defaultdict(set), defaultdict(set)
    for a, b in edges:
        incident[a].add((a,b)); incident[b].add((a,b))
        neighbours[a].add(b); neighbours[b].add(a)
    return dict(graph=graph, loc=loc, coverage=coverage, edges=edges, incident=incident,
                neighbours=neighbours, volume=sum(map(len, neighbours.values())),
                relations=evidence.relations, entities=evidence.entities)


def evidence_ids(index, pairs):
    """Reconstruct all evidence IDs from the originating projection and directed pairs."""
    return sorted({i for p in pairs for i in index['edges'][tuple(p)]['evidence']})


def edge_summary(index, pairs):
    pairs = sorted(set(pairs))
    evidence = evidence_ids(index,pairs)
    return dict(file_edges=[list(p) for p in pairs], evidence_count=len(evidence),
                directed_count=len(pairs),
                relationship_composition=dict(sorted(Counter(index['relations'][i]['kind'] for i in evidence).items())),
                contexts=sorted({c for p in pairs for c in index['edges'][p]['contexts']}))


def source_size(index, members):
    members = set(members)
    return sum(index['loc'].get(i,0) for i in members), sorted(members-index['loc'].keys())


LOCALITY_HOPS = 3


def expansion(index, members, direction):
    """Cumulative observed file reach, not required reading or runtime impact."""
    seen = set(members)
    frontier = set(members)
    rows = []
    lines = unavailable = 0
    for hop in range(LOCALITY_HOPS + 1):
        if hop:
            following = set()
            for i in frontier:
                for a, b in index['incident'].get(i, ()):
                    if direction != 'incoming' and a == i:
                        following.add(b)
                    if direction != 'outgoing' and b == i:
                        following.add(a)
            frontier = following - seen
            seen.update(frontier)
        new_lines, missing = source_size(index, frontier)
        lines += new_lines
        unavailable += len(missing)
        rows.append(dict(hop=hop, files=len(seen), source_lines=lines,
                         unavailable_source_files=unavailable))
    return rows


def semantic_boundary(index, pairs):
    """Observed target entities in the selected projection, not declared API.

    Keep context-specific entity identities distinct. Targetless occurrences
    remain explicit; directed pairs recover exact evidence from the projection.
    """
    targets = defaultdict(set)
    counts = Counter()
    missing = 0
    for a, b in pairs:
        for rid in index['edges'][a, b]['evidence']:
            target = index['relations'][rid]['target']
            if target is None:
                missing += 1
                continue
            targets[target].add((a, b))
            counts[target] += 1
    return dict(unknown_target_records=missing, targets=[
        dict(entity=i, label=index['entities'][i].get('qualified') or
             index['entities'][i].get('name') or index['entities'][i]['kind'],
             kind=index['entities'][i]['kind'], records=counts[i],
             file_edges=[list(p) for p in sorted(targets[i])])
        for i in sorted(targets, key=lambda i: (-counts[i], i))])


def locality(index, members, groups):
    inbound = {b for a, b in groups['incoming']}
    outbound = {a for a, b in groups['outgoing']}
    boundary = inbound | outbound
    n = len(members)
    return dict(
        interior=sorted(members - boundary),
        incoming_boundary=sorted(inbound), outgoing_boundary=sorted(outbound),
        boundary_files=len(boundary),
        permeability=len(boundary)/n if n else None,
        incoming_permeability=len(inbound)/n if n else None,
        outgoing_permeability=len(outbound)/n if n else None,
        interface={d: semantic_boundary(index, groups[d]) for d in ('incoming','outgoing')},
        expansion={d: expansion(index, members, d) for d in ('incoming','outgoing','combined')})


def locality_scalars(row):
    """Small common summary for historical comparison and bounded context."""
    loc = row['locality']
    return dict(boundary_files=loc['boundary_files'],
                permeability=loc['permeability'],
                incoming_permeability=loc['incoming_permeability'],
                outgoing_permeability=loc['outgoing_permeability'],
                consumed_entities=len(loc['interface']['incoming']['targets']),
                dependency_entities=len(loc['interface']['outgoing']['targets']),
                incoming_unknown_targets=loc['interface']['incoming']['unknown_target_records'],
                outgoing_unknown_targets=loc['interface']['outgoing']['unknown_target_records'],
                incoming_1hop_lines=loc['expansion']['incoming'][1]['source_lines'],
                outgoing_1hop_lines=loc['expansion']['outgoing'][1]['source_lines'],
                combined_2hop_lines=loc['expansion']['combined'][2]['source_lines'],
                combined_2hop_unavailable=loc['expansion']['combined'][2]['unavailable_source_files'])


def scope(index, members, *, include_locality=True):
    """Directed density and binary conductance; undefined denominators are null."""
    members = set(members); graph = index['graph']
    require(members <= graph['nodes'].keys(), 'Unknown scope member')
    touched = set().union(*(index['incident'].get(i,()) for i in members))
    groups = dict(internal=[], incoming=[], outgoing=[])
    for a,b in sorted(touched):
        groups['internal' if a in members and b in members else 'outgoing' if a in members else 'incoming'].append((a,b))
    summaries = {k:edge_summary(index,v) for k,v in groups.items()}
    incoming = {a for a,b in groups['incoming']}; outgoing = {b for a,b in groups['outgoing']}
    external = incoming | outgoing
    internal_pairs = {tuple(sorted(p)) for p in groups['internal']}
    cut_pairs = {tuple(sorted(p)) for p in groups['incoming']+groups['outgoing']}
    cut = len(cut_pairs); volume = 2*len(internal_pairs)+cut
    denom = min(volume,index['volume']-volume); n = len(members)
    cov = Counter(); by_context = defaultdict(Counter)
    for i in sorted(members):
        for c,counts in index['coverage'].get(i,{}).items():
            cov.update(counts); by_context[c].update(counts)
    lines, missing = source_size(index,members); ext_lines, ext_missing = source_size(index,external)
    counts = Counter(a if a in members else b for a,b in groups['incoming']+groups['outgoing'])
    boundary_total = sum(counts.values())
    return (dict(locality=locality(index,members,groups)) if include_locality else {}) | dict(members=sorted(members), source_lines=lines, unavailable_source_files=len(missing),
        unavailable_members=missing, external_source_lines=ext_lines, unavailable_external_files=ext_missing,
        statuses=dict(sorted(Counter(graph['nodes'][i]['status'] for i in members).items())),
        active_contexts=sorted({c for i in members for c in graph['nodes'][i]['active_contexts']}),
        coverage=dict(sorted(cov.items())), coverage_by_context={c:dict(sorted(v.items())) for c,v in sorted(by_context.items())},
        internal_directed=len(groups['internal']), incoming_directed=len(groups['incoming']), outgoing_directed=len(groups['outgoing']),
        undirected_internal=len(internal_pairs), undirected_cut=cut, distinct_external_files=len(external), external_files=sorted(external),
        incoming_only=sorted(incoming-outgoing), outgoing_only=sorted(outgoing-incoming), bidirectional=sorted(incoming&outgoing),
        origin_contexts=sorted(set(summaries['internal']['contexts'])|set(summaries['outgoing']['contexts'])),
        incoming_origin_contexts=summaries['incoming']['contexts'],
        relationship_composition={k:v['relationship_composition'] for k,v in summaries.items()},
        dependencies=summaries, reciprocal_file_pairs=[list(p) for p in sorted(internal_pairs|cut_pairs) if p in index['edges'] and p[::-1] in index['edges']],
        boundary_participation=dict(sorted(counts.items())), boundary_concentration=max(counts.values())/boundary_total if boundary_total else None,
        cohesion=len(groups['internal'])/(n*(n-1)) if n>1 else None, conductance=cut/denom if denom else None)
