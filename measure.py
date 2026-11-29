"""Indexed, occurrence-backed measurements of any file set in one projection.

The index is transient; no semantic records or independent graph are persisted.
"""
from collections import Counter, defaultdict
from capture import require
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
                relations=evidence.relations)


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


def scope(index, members):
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
    return dict(members=sorted(members), source_lines=lines, unavailable_source_files=len(missing),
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
