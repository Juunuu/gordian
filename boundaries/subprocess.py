"""Resolve explicit interpreter/script contracts without running a process."""
NAME = 'process.script'
VERSION = 1
PRODUCERS = {'python','ecmascript'}
FACETS = ['behaviour']


def applicable(producers):
    return (PRODUCERS <= producers.keys() and
            producers['python']['compatibility'].get('boundary_facts',{}).get(NAME) == VERSION)


def resolve(obs):
    from . import reference
    for r in obs.relationships:
        fact = r['evidence'].get('metadata',{}).get('boundary_candidate',{})
        if fact.get('mechanism') != NAME or not obs.workspace_origin(r,'python'):
            continue
        f = obs.by_path.get(fact.get('selector'))
        interpreter = fact.get('binding')
        # Node's ordinary script launcher does not imply a TS loader.
        allowed = {'node': {'javascript'},'python': {'python'}}
        if f and (f['language'] not in allowed.get(interpreter,set()) or not f['active_contexts']):
            f = None
        dest = {'file':f['id'],'bytes':None} if f else None
        refs = {'destination_context_'+str(i):reference('contexts',c)
                for i,c in enumerate(sorted(f['active_contexts']))} if f else {}
        yield r,fact,None,dest,{'references':refs}
