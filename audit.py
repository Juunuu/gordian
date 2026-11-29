"""Observed seams and bounded investigation scopes; no semantic discovery."""
from collections import Counter, defaultdict
from capture import require
from snapshot import digest, fingerprint
from graph import project, selected_contexts
from analysis import VERSION, validate_analysis
from evidence import Evidence
from measure import prepare, scope, edge_summary, source_size
from naming import display, module_paths, assign_tags, island_display

SORTS = ('source_lines','files','internal_directed','boundary_directed','distinct_external_files',
         'cohesion','conductance','boundary_concentration','reciprocal_pairs','cyclic_dependencies')
SEAM_SORTS = ('source_lines','files','boundary_directed','boundary_concentration','reciprocal_pairs','cyclic_dependencies')


def topology(index, partition):
    try:
        import networkx as nx
    except ImportError as e:
        from capture import MapError
        raise MapError('Install the analysis dependency: pip install -r requirements-analysis.txt') from e
    require(nx.__version__==VERSION, 'Audit requires NetworkX '+VERSION)
    directed=nx.DiGraph(); directed.add_nodes_from(sorted(index['graph']['nodes'])); directed.add_edges_from(sorted(index['edges']))
    undirected=directed.to_undirected()
    owner={i:c['id'] for c in partition['communities'] for i in c['members']}
    components=[]; cyclic={}
    for members in sorted(sorted(s) for s in nx.strongly_connected_components(directed) if len(s)>1):
        ident='scc-'+digest(members); cs=sorted({owner[i] for i in members if i in owner})
        member_set=set(members)
        pairs=sorted({p for i in members for p in index['incident'][i] if set(p)<=member_set})
        components.append(dict(id=ident,members=members,communities=cs,cross_community=len(cs)>1,**edge_summary(index,pairs)))
        for p in pairs: cyclic[p]=ident
    quotient=nx.DiGraph(); quotient.add_nodes_from(sorted(c['id'] for c in partition['communities']))
    quotient.add_edges_from(sorted((q['source'],q['target']) for q in partition['quotient']))
    return dict(strong_components=components,
                quotient_cycle_components=sorted(sorted(s) for s in nx.strongly_connected_components(quotient) if len(s)>1),
                reciprocal_file_pairs=[list(p) for p in sorted(index['edges']) if p[0]<p[1] and p[::-1] in index['edges']],
                articulation_points=sorted(nx.articulation_points(undirected)),
                bridge_edges=sorted(sorted(p) for p in nx.bridges(undirected)),
                degrees={i:dict(incoming=directed.in_degree(i),outgoing=directed.out_degree(i)) for i in sorted(directed)},
                isolated_active_files=sorted(i for i,n in index['graph']['nodes'].items() if n['status']=='isolated')),cyclic


def seam_measure(index, pairs, left, right, cyclic=None):
    pairs=sorted(set(pairs)); forward=[p for p in pairs if p[0] in left]; backward=[p for p in pairs if p[0] in right]
    participants={i for p in pairs for i in p}; unordered={tuple(sorted(p)) for p in pairs}; pairset=set(pairs)
    counts=Counter(i for p in pairs for i in p); n=len(pairs)
    side_a=sorted(participants&left); side_b=sorted(participants&right)
    lines, missing=source_size(index,participants); m=scope(index,participants)
    result=dict(members=sorted(participants), side_a=side_a,side_b=side_b,source_lines=lines,unavailable_members=missing,
        a_to_b=edge_summary(index,forward),b_to_a=edge_summary(index,backward),**edge_summary(index,pairs),
        unordered_file_pairs=len(unordered),reciprocal_file_pairs=[list(p) for p in sorted(unordered) if p in pairset and p[::-1] in pairset],
        boundary_participation=dict(sorted(counts.items())), boundary_concentration=max(counts.values())/n if n else None,
        side_concentration=[max(counts[i] for i in side)/n if side else None for side in (side_a,side_b)],
        directional_imbalance=abs(len(forward)-len(backward))/n if n else None,
        coverage=m['coverage'],coverage_by_context=m['coverage_by_context'],active_contexts=m['active_contexts'])
    if cyclic is not None:
        result.update(cyclic_file_edges=[list(p) for p in pairs if p in cyclic],strong_components=sorted({cyclic[p] for p in pairs if p in cyclic}))
    return result


def seams(index, partition, cyclic, identity, measurement=None):
    communities={c['id']:c for c in partition['communities']}; grouped=defaultdict(list)
    for q in partition['quotient']:
        grouped[tuple(sorted((q['source'],q['target'])))].extend(map(tuple,q['file_edges']))
    result=[]
    for (a,b),pairs in sorted(grouped.items()):
        left=set(communities[a]['members']); right=set(communities[b]['members'])
        row=dict(id='s-'+digest([identity,a,b]),label=communities[a]['label']+' ↔ '+communities[b]['label'],
                 communities=[a,b], **seam_measure(index,pairs,left,right,cyclic))
        if measurement is not None:
            # Same original community memberships, never recluster the second lens.
            cross={p for i in left for p in measurement['incident'].get(i,()) if (p[0] in left and p[1] in right) or (p[1] in left and p[0] in right)}
            row['measurement']=seam_measure(measurement,cross,left,right)
        else: row['measurement']=None
        result.append(row)
    assign_tags(result)
    return result


def grow(index, seeds, allowed, budget):
    """Connected growth by number of binary links to scope, then smaller LOC, then ID.

    Unknown-sized or oversized mandatory seeds are retained but growth stops.
    Optional unknown/oversized files are not silently treated as free.
    """
    chosen=set(seeds); allowed=set(allowed); loc=index['loc']; require(chosen<=allowed,'Seed outside candidate set')
    lines,missing=source_size(index,chosen)
    if missing or lines>budget: return sorted(chosen)
    remaining=allowed-chosen
    frontier=Counter(j for i in chosen for j in index['neighbours'].get(i,()) if j in remaining)
    while frontier:
        fitting=[i for i in frontier if i in loc and lines+loc[i]<=budget]
        if not fitting: break
        i=min(fitting,key=lambda i:(-frontier[i],loc[i],i)); chosen.add(i); lines+=loc[i]; del frontier[i]
        for j in index['neighbours'].get(i,()):
            if j in allowed and j not in chosen: frontier[j]+=1
    return sorted(chosen)


def rank(rows, criterion, seam=False):
    def value(r):
        m=r if seam else r['measurement']
        if criterion=='files': return len(r['members'])
        if criterion=='boundary_directed': return m['directed_count'] if seam else m['incoming_directed']+m['outgoing_directed']
        if criterion=='reciprocal_pairs': return len(m['reciprocal_file_pairs'])
        if criterion=='cyclic_dependencies': return len(r['cyclic_file_edges'])
        return m[criterion]
    return sorted(rows,key=lambda r:(value(r) is None,-(value(r) or 0),r['id']))


def discover(snapshot, paths, analysis, graph, *, level=None, method='community', seed=None,
             budget=5000, measurement_lens='combined', order='source_lines', min_lines=0):
    require(type(budget) is int and budget>0,'Budget must be positive')
    require(type(min_lines) is int and min_lines>=0 and (method=='seams' or min_lines<=budget),'Invalid minimum line filter')
    require(method in ('community','file','seam','seams'),'Unknown discovery method')
    require(order in (SEAM_SORTS if method=='seams' else SORTS),'Unsupported ordering criterion')
    require(graph['parameters']==analysis['projection'],'Discovery projection mismatch')
    level=len(analysis['levels'])-1 if level is None else level
    require(type(level) is int and 0<=level<len(analysis['levels']),'Invalid partition level')
    partition=analysis['levels'][level]; identity=digest(analysis)
    measured=graph if measurement_lens=='discovery' else project(snapshot,lens=measurement_lens,contexts=graph['parameters']['contexts'])
    ev=Evidence(snapshot,paths)
    ix=prepare(snapshot,graph,paths,ev); mx=ix if measured==graph else prepare(snapshot,measured,paths,ev)
    topo,cyclic=topology(ix,partition)
    ss=seams(ix,partition,cyclic,[graph['parameters'],level,sorted(c['id'] for c in partition['communities'])],mx if mx is not ix else None); seam_by_id={s['id']:s for s in ss}
    files=ev.files; modules=module_paths(snapshot,graph,ev)
    owner={i:c['id'] for c in partition['communities'] for i in c['members']}
    islands={}
    def add(members, seeds, candidates, origin, seam=None):
        members=sorted(set(members)); key='i-'+digest(members); selected=set(members)
        omitted=set(candidates)-selected
        used,_=source_size(ix,members)
        record=dict(method=origin[0],origin=origin[1],seeds=sorted(seeds),omitted_candidates=sorted(omitted),
                    omitted_details=[dict(file=i,source_lines=ix['loc'].get(i),
                        reason='unavailable' if i not in ix['loc'] else 'oversized' if ix['loc'][i]>budget else 'remaining_budget' if used+ix['loc'][i]>budget else 'not_selected') for i in sorted(omitted)])
        if seam:
            record['omitted_seam_file_edges']=[p for p in seam['file_edges'] if not set(p)<=selected]
        if key in islands:
            if record not in islands[key]['origins']: islands[key]['origins'].append(record)
            return
        m=scope(mx,members); lines=m['source_lines']; missing=m['unavailable_members']
        name=display(members,files,modules)
        islands[key]=dict(id=key,members=members,**name,origins=[record],
            budget_status='exceeded' if lines>budget else 'unknown' if missing else 'within',
            measurement=m, discovery=scope(ix,members) if mx is not ix else None,
            communities=sorted({owner[i] for i in members if i in owner}),
            cyclic_file_edges=[list(p) for p in sorted({p for i in members for p in ix['incident'].get(i,())}) if p in cyclic])
    def fits(members):
        lines,missing=source_size(ix,members); return not missing and lines<=budget
    if method=='community':
        child_maps=[{i:c for c in l['communities'] for i in c['members']} for l in analysis['levels']]
        require(seed is None,'Community discovery does not take a seed')
        def visit(members, c, k):
            if fits(members):
                pending=set(members)
                while pending:
                    stack=[min(pending)]; component=set(stack); pending.difference_update(component)
                    while stack:
                        for j in ix['neighbours'].get(stack.pop(),()):
                            if j in pending: pending.remove(j); component.add(j); stack.append(j)
                    add(component,[],c['members'],('community',c['id']))
                return
            if k>0:
                children=sorted({child_maps[k-1][i]['id']:child_maps[k-1][i]['members'] for i in members}.values())
                if len(children)>1:
                    for child in children: visit(child,c,k-1)
                    return
                if children: visit(children[0],c,k-1); return
            pending=set(members); member_set=set(members)
            degree={i:len(set(ix['neighbours'].get(i,()))&member_set) for i in members}
            while pending:
                i=min(pending,key=lambda i:(-degree[i],i))
                chosen=grow(ix,[i],members,budget); add(chosen,[i],c['members'],('community',c['id'])); pending.difference_update(chosen)
        for c in partition['communities']: visit(c['members'],c,level)
    elif method=='file':
        require(seed in graph['nodes'],'Unknown seed file')
        chosen=grow(ix,[seed],graph['nodes'],budget)
        frontier=set().union(*(ix['neighbours'].get(i,()) for i in chosen))
        add(chosen,[seed],set(chosen)|frontier,('file',seed))
    elif method=='seam':
        if seed not in seam_by_id:
            matches=[s['id'] for s in ss if s['tag']==seed]
            require(len(matches)==1,'Unknown seam identifier or tag (use --seams)'); seed=matches[0]
        s=seam_by_id[seed]
        # Grow on seam edges only: every candidate starts with both endpoints.
        neighbours=defaultdict(set)
        for a,b in s['file_edges']: neighbours[a].add(b); neighbours[b].add(a)
        seam_ix=dict(ix,neighbours=neighbours)
        pending={tuple(sorted(p)) for p in s['file_edges']}
        while pending:
            p=min(pending,key=lambda p:(-sum(len(neighbours[i]) for i in p),p))
            chosen=grow(seam_ix,p,s['members'],budget); add(chosen,p,s['members'],('seam',seed),s)
            selected=set(chosen); pending={q for q in pending if not set(q)<=selected}
    else: require(seed is None,'Seam listing does not take a seed')
    rows=list(islands.values())
    for r in rows:r.update(island_display(r['members'],files,modules,r['origins']))
    duplicates=Counter(r['label'] for r in rows)
    for r in rows:
        if duplicates[r['label']]>1 and not any(o['seeds'] for o in r['origins']):
            anchor=min(files[i]['path'].removeprefix('workspace/') for i in r['members'])
            r['label']+=f' · member {anchor}'
            r['label_basis']+=' + representative membership path'
    assign_tags(rows)
    # A filter never conceals an oversized or unknown mandatory scope.
    rows=[r for r in rows if r['measurement']['source_lines']>=min_lines or r['budget_status']!='within']
    if method=='seams': ss=[s for s in ss if s['source_lines']>=min_lines or s['unavailable_members']]
    participation=defaultdict(list)
    for s in ss:
        for i in s['members']: participation[i].append(s['id'])
    return dict(schema=3,snapshot_fingerprint=fingerprint(snapshot),analysis_id=identity,level=level,
        analysis_config={k:analysis[k] for k in ('resolution','seed','projection','algorithm','dependency_version')},
        discovery_projection=graph['parameters'],measurement_projection=measured['parameters'],
        compilation_contexts=selected_contexts(snapshot,graph),
        parameters=dict(method=method,seed=seed,budget=budget,measurement_lens=measurement_lens,order=order,min_lines=min_lines),
        selection_algorithm='connected-binary-frontier-v1',topology=topo,
        seam_participation={i:sorted(v) for i,v in sorted(participation.items())},
        seams=rank(ss,order if method=='seams' else 'boundary_directed',True),islands=rank(rows,order) if method!='seams' else [],
        limitations=snapshot['limitations'], snapshot_status=snapshot['status'])


def validate_audit(snapshot,paths,analysis,graph,audit):
    require(audit['schema']==3 and audit['snapshot_fingerprint']==fingerprint(snapshot) and audit['analysis_id']==digest(analysis),
            'Audit belongs to a different snapshot or analysis')
    require(audit==discover(snapshot,paths,analysis,graph,level=audit['level'],**audit['parameters']),
            'Audit differs from regenerated evidence or selection')
    return audit
