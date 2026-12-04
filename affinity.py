"""Versioned, transient architectural affinity over exact projected file pairs.

No synthetic edges, no changes to observations, no frontend-specific weights.
Weights are heuristics for discovery, never measurements of observed coupling.
"""
from collections import Counter, defaultdict
from math import sqrt, log1p, fsum

VERSION = 'semantic-directed-v1'
FACETS = {'behaviour': 1.0, 'structure': 1.0, 'api': .5}
GENERIC_ROOTS = {'workspace', 'workspace/.root', '.root', '.'}
SUPPORT_ROLES = {'integration-test', 'unit-test', 'test-support', 'example', 'benchmark', 'build-script'}


def roots(paths):
    return {p[0] for p in paths if p and p[0] not in GENERIC_ROOTS}


def endpoint(entity):
    """Context-independent identity for an interaction endpoint."""
    if not entity:
        return ()
    source = entity.get('source') or {}
    while 'file' not in source and source.get('mapping'):
        source = source['mapping']
    return (source.get('file'), tuple(source.get('bytes') or ()),
            entity.get('kind'), entity.get('name') or entity.get('qualified'))


def weights(graph, relations=None, entities=None, modules=None, roles=None):
    relations, entities, modules, roles = relations or {}, entities or {}, modules or {}, roles or {}
    edges = sorted(graph['edges'], key=lambda e: (e['source'], e['target']))
    indegree = Counter(e['target'] for e in edges)
    outdegree = Counter(e['source'] for e in edges)
    ownership = {i: roots(p) for i, p in modules.items()}
    result = {}
    for e in edges:
        a, b = e['source'], e['target']
        # Distinct semantic targets per facet; repeated sites and compilation
        # contexts do not multiply an otherwise identical interaction.
        interactions = defaultdict(set)
        for i in e.get('evidence', ()):
            r = relations.get(i)
            if r is None:
                continue
            target = endpoint(entities.get(r.get('target')))
            facets = r.get('facets') or ('other',)
            for facet in facets:
                interactions[facet].add((target, r.get('resolution') == 'contract'))
        strength = 0.0
        for facet, values in sorted(interactions.items()):
            local = {v for v, contract in values if not contract}
            contracts = {v for v, contract in values if contract} - local
            # Saturating diversity. A contract describes a seam rather than
            # strong shared ownership; ordinary interactions remain intact.
            strength += FACETS.get(facet, .5) * (
                min(2.0, log1p(len(local))) + .25 * min(2.0, log1p(len(contracts))))
        if not interactions:
            strength = 1.0
        # Discount ubiquitous providers and broad orchestrators while
        # retaining all directed dependencies and strictly positive weights.
        normalise = sqrt(indegree[b] * outdegree[a])
        own_a, own_b = ownership.get(a, set()), ownership.get(b, set())
        ownership_factor = 1.2 if own_a & own_b else .8 if own_a and own_b else 1.0
        ra, rb = set(roles.get(a, ())), set(roles.get(b, ()))
        support_a = bool(ra) and ra <= SUPPORT_ROLES
        support_b = bool(rb) and rb <= SUPPORT_ROLES
        role_factor = .5 if support_a != support_b else 1.0
        result[a, b] = max(.000001, strength * ownership_factor * role_factor / normalise)
    return result


def index_weights(weighted):
    incident = defaultdict(list)
    for (a, b), w in sorted(weighted.items()):
        incident[a].append((a,b,w))
        incident[b].append((a,b,w))
    return incident


def separation(incident, members):
    """Affinity retention: share of incident affinity kept inside the scope.
    Each directed pair counts once, regardless of how many members touch it.
    """
    selected = set(members)
    internal, cut = [], []
    for a in sorted(selected):
        for source, target, weight in incident.get(a, ()):
            if source in selected and target in selected:
                if a == source:
                    internal.append(weight)
            else:
                cut.append(weight)
    inside, outside = fsum(internal), fsum(cut)
    total = inside + outside
    return dict(affinity_internal=round(inside, 9), affinity_cut=round(outside, 9),
                affinity_retention=round(inside / total, 9) if total else None)
