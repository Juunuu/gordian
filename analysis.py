"""Deterministic hierarchical discovery on semantic affinity; exact dependency measurements."""
import math
from common import MapError, require
from graph import project
from snapshot import fingerprint
from evidence import Evidence
from affinity import VERSION as AFFINITY_VERSION, weights, index_weights, separation
from naming import module_paths
from roles import classify
from collections import Counter

VERSION = '3.6.1'
ALGORITHM = 'networkx.louvain_communities'
HIERARCHY = 'recursive-connected-stable-v1'
NAMING = 'distinctive-vocabulary-v1'
CONFIG_KEYS = ('algorithm', 'dependency_version', 'weighting', 'hierarchy', 'naming', 'resolution', 'seed')
MIN_GAIN = .025
MIN_AGREEMENT = .65
DEFAULT_SEED = 0


def parameters(resolution, seed):
    require(type(resolution) in (int, float) and math.isfinite(resolution) and resolution > 0,
            'Resolution must be finite and positive')
    require(type(seed) is int and 0 <= seed < 2**32, 'Seed must be an integer in [0, 2^32)')
    return dict(algorithm=ALGORITHM, dependency_version=VERSION, weighting=AFFINITY_VERSION,
                hierarchy=HIERARCHY, naming=NAMING, resolution=float(resolution), seed=seed)


def affinity(snapshot, graph, ev):
    modules = module_paths(snapshot, graph, ev)
    roles = {i: classify(ev.files[i], ev.contexts) for i in graph['nodes']}
    return weights(graph, ev.relations, ev.entities, modules, roles)


def agreement(a, b):
    """Pairwise F1 of co-membership, excluding the abundant true negatives."""
    def pairs(n): return n * (n - 1) // 2
    left = {i:k for k,g in enumerate(a) for i in g}
    right = {i:k for k,g in enumerate(b) for i in g}
    overlap = Counter((left[i], right[i]) for i in left)
    total = sum(pairs(len(g)) for g in a) + sum(pairs(len(g)) for g in b)
    return 2 * sum(pairs(n) for n in overlap.values()) / total if total else 1.0


def partition_levels(graph, resolution=1.0, seed=DEFAULT_SEED, *, weighted=None):
    """Connected recursive cuts, stored fine-to-coarse for existing consumers.

    The initial cut is inferred inside each connected component. Subdivision
    is accepted only with positive local modularity improvement and reasonable
    agreement under a second seed. Neither file count nor directory membership
    dictates the number of systems. Singleton isolates are retained.
    """
    parameters(resolution, seed)
    try:
        import networkx as nx
    except ImportError as e:
        raise MapError('Install the analysis dependency: pip install -r requirements-analysis.txt') from e
    require(nx.__version__ == VERSION, 'Analysis requires NetworkX '+VERSION)
    ids = sorted(i for i, n in graph['nodes'].items() if n['status'] != 'inactive')
    index = {i: j for j, i in enumerate(ids)}
    g = nx.DiGraph()
    g.add_nodes_from(range(len(ids)))
    weighted = weights(graph) if weighted is None else weighted
    g.add_weighted_edges_from((index[a], index[b], w) for (a,b),w in sorted(weighted.items()))
    def canonical(groups):
        return sorted(sorted(x) for x in groups)
    def connected(sub, groups):
        return canonical(c for members in groups for c in nx.weakly_connected_components(sub.subgraph(members)))
    def split(members):
        if len(members) < 4:
            return [members]
        sub = g.subgraph(members).copy()
        if not sub.number_of_edges():
            return [members]
        def candidate(s):
            raw = nx.community.louvain_communities(sub, weight='weight', resolution=resolution,
                                                   seed=s, backend='networkx')
            groups = connected(sub, raw)
            q = nx.community.modularity(sub, groups, weight='weight', resolution=resolution)
            return groups, q
        a, qa = candidate(seed)
        b, qb = candidate((seed + 1) % 2**32)
        if qb > qa + 1e-12 or (abs(qa-qb) <= 1e-12 and b < a):
            a, b, qa = b, a, qb
        # One-community modularity is 1-resolution, including directed graphs.
        if len(a) < 2 or qa - (1-resolution) < MIN_GAIN or agreement(a,b) < MIN_AGREEMENT:
            return [members]
        return a
    current = canonical(c for component in canonical(nx.weakly_connected_components(g)) for c in split(component))
    levels = [current]
    terminal = set()
    while True:
        refined = []
        for members in current:
            key = tuple(members)
            children = [members] if key in terminal else split(members)
            if children == [members]:
                terminal.add(key)
            refined.extend(children)
        next_level = canonical(refined)
        if next_level == current:
            break
        levels.append(next_level)
        current = next_level
    return [canonical([ids[j] for j in members] for members in cut) for cut in reversed(levels)]


def community_id(members):
    # Stable across enumeration and levels; not stable across a membership change.
    from snapshot import digest
    return 'c-'+digest(sorted(set(members)))


def measurements(snapshot, graph, paths, partitions, *, weighted=None, evidence=None):
    """One scope operation for community and audit measurements."""
    from measure import prepare, scope
    from naming import community_names, assign_tags
    ev=evidence or Evidence(snapshot,paths)
    index = prepare(snapshot, graph, paths, ev)
    files = ev.files
    modules = module_paths(snapshot, graph, ev)
    incident = index_weights(affinity(snapshot, graph, ev) if weighted is None else weighted)
    from naming import vocabulary
    words = vocabulary(files, modules, ev, graph)
    result = []
    for partition in partitions:
        communities=[]; by_file={}; quotient={}
        names = community_names(partition, files, modules, words)
        for members, name in zip(partition, names):
            ident=community_id(members)
            by_file.update((i,ident) for i in members)
            communities.append(dict(id=ident, **name, **scope(index,members), **separation(incident,members)))
        assign_tags(communities)
        for e in graph['edges']:
            a,b=e['source'],e['target']; x,y=by_file[a],by_file[b]
            if x==y: continue
            q=quotient.setdefault((x,y),dict(source=x,target=y,file_edges=[],kinds=set(),contexts=set(),evidence_count=0))
            q['file_edges'].append([a,b]); q['kinds'].update(e['kinds']); q['contexts'].update(e['contexts']); q['evidence_count']+=len(e['evidence'])
        for q in quotient.values():
            q.update(file_edges=sorted(q['file_edges']), kinds=sorted(q['kinds']), contexts=sorted(q['contexts']),directed_count=len(q['file_edges']))
        result.append(dict(communities=communities,quotient=[quotient[k] for k in sorted(quotient)]))
    return result


def analyse(snapshot, graph, paths, resolution=1.0, seed=DEFAULT_SEED):
    config = parameters(resolution, seed)
    ev = Evidence(snapshot, paths)
    weighted = affinity(snapshot, graph, ev)
    levels = partition_levels(graph, resolution, seed, weighted=weighted)
    return dict(schema=3, snapshot_fingerprint=fingerprint(snapshot), projection=graph['parameters'],
                **config, levels=measurements(snapshot, graph, paths, levels, weighted=weighted, evidence=ev))


def validate_analysis(snapshot, paths, analysis):
    """Validate artifact compatibility and all derived metrics without loading NetworkX.

    This is structural validation, not proof that the recorded partition maximizes
    modularity. Regenerate using analyse to independently reproduce the algorithm.
    """
    require(analysis['schema']==3 and analysis['snapshot_fingerprint']==fingerprint(snapshot),
            'Analysis belongs to a different snapshot or schema')
    config = parameters(analysis['resolution'], analysis['seed'])
    require(all(analysis.get(k)==v for k,v in config.items()), 'Unsupported analysis algorithm/configuration; regenerate analysis with analyse')
    graph = project(snapshot, **analysis['projection'])
    require(graph['parameters']==analysis['projection'], 'Noncanonical projection parameters')
    eligible = {i for i,n in graph['nodes'].items() if n['status']!='inactive'}
    partitions = []
    previous = None
    require(bool(analysis['levels']), 'Missing partition levels')
    for level in analysis['levels']:
        groups = [c['members'] for c in level['communities']]
        require(groups==sorted(groups) and all(g and g==sorted(set(g)) for g in groups), 'Noncanonical communities')
        owner = {i:j for j,g in enumerate(groups) for i in g}
        require(set(owner)==eligible and sum(map(len,groups))==len(eligible), 'Incomplete or overlapping partition')
        require(all(len(g)==1 or all(not graph['nodes'][i]['isolated'] for i in g) for g in groups), 'Isolated file merged into a community')
        if previous is not None:
            require(all(len({owner[i] for i in g})==1 for g in previous), 'Partition levels are not nested')
        previous=groups; partitions.append(groups)
    require(analysis['levels']==measurements(snapshot, graph, paths, partitions), 'Analysis measurements or quotient differ from projection')
    return graph
