"""Louvain partitions and descriptive measurements of the directed projection."""
import math
from capture import MapError, require
from graph import project
from snapshot import fingerprint
from evidence import Evidence

VERSION = '3.6.1'
ALGORITHM = 'networkx.louvain_partitions'
DEFAULT_SEED = 0


def parameters(resolution, seed):
    require(type(resolution) in (int, float) and math.isfinite(resolution) and resolution > 0,
            'Resolution must be finite and positive')
    require(type(seed) is int and 0 <= seed < 2**32, 'Seed must be an integer in [0, 2^32)')
    return dict(algorithm=ALGORITHM, dependency_version=VERSION, weighting='binary_undirected',
                resolution=float(resolution), seed=seed)


def partition_levels(graph, resolution=1.0, seed=DEFAULT_SEED):
    """Temporary integer-indexed graph avoids hash-dependent iteration on string IDs."""
    parameters(resolution, seed)
    try:
        import networkx as nx
    except ImportError as e:
        raise MapError('Install the analysis dependency: pip install -r requirements-analysis.txt') from e
    require(nx.__version__ == VERSION, 'Analysis requires NetworkX '+VERSION)
    ids = sorted(i for i, n in graph['nodes'].items() if n['status'] != 'inactive')
    index = {i: j for j, i in enumerate(ids)}
    undirected = nx.Graph()
    undirected.add_nodes_from(range(len(ids)))
    undirected.add_edges_from(sorted({tuple(sorted((index[e['source']], index[e['target']]))) for e in graph['edges']}))
    if not undirected.number_of_edges():
        return [[[i] for i in ids]]
    return [sorted(sorted(ids[j] for j in group) for group in partition)
            for partition in nx.community.louvain_partitions(undirected, weight=None, resolution=resolution, seed=seed,
                                                              backend='networkx')]


def community_id(members):
    # Stable across enumeration and levels; not stable across a membership change.
    from snapshot import digest
    return 'c-'+digest(sorted(set(members)))


def measurements(snapshot, graph, paths, partitions):
    """One scope operation for community and audit measurements."""
    from measure import prepare, scope
    from naming import module_paths, display, assign_tags
    ev=Evidence(snapshot,paths)
    index = prepare(snapshot, graph, paths, ev)
    files = ev.files
    modules = module_paths(snapshot, graph, ev)
    result = []
    for partition in partitions:
        communities=[]; by_file={}; quotient={}
        for members in partition:
            ident=community_id(members)
            by_file.update((i,ident) for i in members)
            communities.append(dict(id=ident, **display(members,files,modules), **scope(index,members)))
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
    levels = partition_levels(graph, resolution, seed)
    return dict(schema=3, snapshot_fingerprint=fingerprint(snapshot), projection=graph['parameters'],
                **config, levels=measurements(snapshot, graph, paths, levels))


def validate_analysis(snapshot, paths, analysis):
    """Validate artifact compatibility and all derived metrics without loading NetworkX.

    This is structural validation, not proof that the recorded partition maximizes
    modularity. Regenerate using analyse to independently reproduce the algorithm.
    """
    require(analysis['schema']==3 and analysis['snapshot_fingerprint']==fingerprint(snapshot),
            'Analysis belongs to a different snapshot or schema')
    config = parameters(analysis['resolution'], analysis['seed'])
    require(all(analysis.get(k)==v for k,v in config.items()), 'Unsupported analysis algorithm/configuration')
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
