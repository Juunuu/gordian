"""One directed projection of canonical relationship records; no analytical dependencies."""
from collections import defaultdict
from capture import require
from evidence import Evidence

# Vocabulary emitted by Snapshot.convert and the pinned extractor. Constructors are calls;
# generic references are intentionally only in Combined. Lenses can overlap.
LENSES = {
    'combined': None,
    'behaviour': frozenset({'call', 'method', 'operator_method', 'operator',
                            'function_item_value', 'field_reference', 'trait_contract', 'expands_macro'}),
    'structure': frozenset({'type', 'field_reference', 'implements', 'trait_contract'}),
    'api': frozenset({'import', 'reexport', 'declares_module', 'includes_source'}),
}
KINDS = frozenset().union(*(v for v in LENSES.values() if v is not None), {'reference'})


def selection(snapshot, lens='combined', contexts=None, kinds=None):
    """Filter occurrences by originating context AND kind before aggregating.

    None means all; explicit kinds override the lens (not an independent second filter).
    Every workspace file stays visible. Active means explicit membership in a selected
    context; an observed endpoint without such membership is referenced-only (or
    origin-only). Isolation is a degree property, independent of membership.
    """
    require(lens in LENSES, 'Unknown lens: '+str(lens))
    known = {c['id'] for c in snapshot['contexts']}
    selected = known if contexts is None else set(contexts)
    require(selected <= known, 'Unknown compilation context ID(s)')
    allowed = LENSES[lens] if kinds is None else frozenset(kinds)
    if kinds is not None:
        require(lens == 'combined', 'Explicit kinds require the combined lens')
        require(allowed <= KINDS, 'Unknown relationship kind(s): '+', '.join(sorted(allowed-KINDS)))
    # Keep the default inclusive of any unscoped evidence, as P0 was. Explicit
    # selections never admit an unknown or unscoped origin.
    params = dict(lens=lens, contexts=None if contexts is None else sorted(selected),
                  kinds=None if kinds is None else sorted(allowed))
    return params, selected, allowed


def matches(record, params, allowed, selected=None):
    return ((params['contexts'] is None or record['context'] in (params['contexts'] if selected is None else selected)) and
            (allowed is None or record['kind'] in allowed))


def workspace_pair(record, files):
    a,b=record['from_file'],record['to_file']
    return (record['resolution'] in ('resolved','contract') and a!=b and a in files and b in files and files[a]['workspace'] and files[b]['workspace'])


def file_status(active, incident):
    return ('active' if incident else 'isolated') if active else ('referenced' if incident else 'inactive')


def project(snapshot, lens='combined', contexts=None, kinds=None, *, evidence=None):
    params, selected, allowed = selection(snapshot,lens,contexts,kinds)
    files = {i:f for i,f in (evidence or Evidence(snapshot)).files.items() if f['workspace']}
    grouped = defaultdict(list)
    for r in snapshot['relationships']:
        a, b = r['from_file'], r['to_file']
        if not matches(r,params,allowed,selected): continue
        if not workspace_pair(r,files):
            continue
        grouped[a, b].append(r)
    edges = []
    incoming, outgoing = set(), set()
    for (a, b), rs in sorted(grouped.items()):
        outgoing.add(a); incoming.add(b)
        edges.append(dict(source=a, target=b, kinds=sorted({r['kind'] for r in rs}),
                          contexts=sorted({r['context'] for r in rs if r['context'] is not None}),
                          evidence=sorted(r['id'] for r in rs)))
    nodes = {}
    for i, f in sorted(files.items()):
        active = sorted(set(f['active_contexts']) & selected)
        incident = i in incoming or i in outgoing
        status = file_status(active,incident)
        nodes[i] = dict(status=status, active_contexts=active, isolated=not incident,
                        referenced=i in incoming, originating=i in outgoing)
    return dict(schema=2, parameters=params, nodes=nodes, edges=edges)


def selected_contexts(snapshot, graph):
    ids = graph['parameters']['contexts']
    return sorted(c['id'] for c in snapshot['contexts']) if ids is None else ids


def context_label(c):
    if not c.get('member') and c.get('model'):
        return c['root']+' ('+c['model']+')'
    return f"{c.get('package', '?')} / {c.get('target_name', '?')} ({', '.join(c.get('target_kind', []))}{'; test' if c.get('test') else ''})"
