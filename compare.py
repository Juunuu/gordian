"""Historical correspondence over immutable snapshots. No semantic discovery."""
from collections import Counter, defaultdict
from common import require
from snapshot import site_file, fingerprint, digest, canonical
from evidence import Evidence
from graph import project, selection
from measure import prepare, scope
from roles import classify
from context import resolve, compact, render, safe, short_ids, path_aliases, shorten, interleave, retrieve_records


def unique_pairs(left, right, key_left, key_right):
    """Only match unique keys on both sides; preserve collisions."""
    def group(rows, key):
        out=defaultdict(list)
        for i in sorted(rows):
            k=key(rows[i])
            if k is not None: out[k].append(i)
        return out
    a,b=group(left,key_left),group(right,key_right)
    pairs={}; ambiguous=[]
    for k in sorted(a.keys() & b.keys(),key=str):
        if len(a[k])==len(b[k])==1: pairs[a[k][0]]=b[k][0]
        else: ambiguous.append(dict(before=a[k],after=b[k]))
    return pairs,ambiguous


def files_correspond(a,b):
    x,y=a.files,b.files
    same={i:i for i in x.keys() & y.keys() if x[i]['workspace']==y[i]['workspace']}
    # Never infer relocations for uncaptured dependencies or generated outputs.
    def key(f): return f['sha256'] if f['workspace'] and not f['generated'] else None
    moved,amb=unique_pairs({i:f for i,f in x.items() if i not in same},
                           {i:f for i,f in y.items() if i not in same},key,key)
    return dict(sorted((same|moved).items())),amb


def contexts_correspond(a,b,fm):
    def root(c,ev,side):
        i=digest(c['root'])
        if i not in ev.files: return c['root']
        if side==0 and i in fm: return b.files[fm[i]]['path']
        return c['root']
    def anchor(c,ev,side):
        return (c['producer'],root(c,ev,side),canonical(c['anchor']))
    def config(c,ev,side):
        return (anchor(c,ev,side),canonical(c['configuration']))
    x,y=a.contexts,b.contexts
    exact={i:i for i in x.keys() & y.keys()}
    xr={i:c for i,c in x.items() if i not in exact}; yr={i:c for i,c in y.items() if i not in exact}
    pairs,amb=unique_pairs(xr,yr,lambda c:config(c,a,0),lambda c:config(c,b,1))
    cm=dict(sorted((exact|pairs).items()))
    remaining_a={i:c for i,c in x.items() if i not in cm}; mapped=set(cm.values()); remaining_b={i:c for i,c in y.items() if i not in mapped}
    changed,anchor_amb=unique_pairs(remaining_a,remaining_b,lambda c:anchor(c,a,0),lambda c:anchor(c,b,1))
    return cm,dict(pairs=[dict(before=i,after=j,status='exact' if i==j else 'equivalent-configuration',dependency_changed=x[i].get('deps')!=y[j].get('deps'),version_changed=x[i].get('version')!=y[j].get('version')) for i,j in cm.items()],
        configuration_changed=[dict(before=i,after=j) for i,j in sorted(changed.items())],ambiguous=amb+anchor_amb,
        unmatched_before=sorted(remaining_a),unmatched_after=sorted(remaining_b))


def compatibility(a,b,cm,requested,after_requested=None):
    x,y=a.snapshot,b.snapshot; sx,sy=x['selection'],y['selection']
    incompatible_producers={p for p in x['producers'].keys() & y['producers'].keys() if x['producers'][p]['compatibility']!=y['producers'][p]['compatibility']}
    incompatible=['producer:'+p for p in sorted(incompatible_producers)]
    changed={k:[sx.get(k),sy.get(k)] for k in sorted(sx.keys()|sy.keys()) if sx.get(k)!=sy.get(k)}
    left=set(a.contexts) if requested is None else set(requested)
    right=set(b.contexts) if after_requested is None else set(after_requested)
    if requested is not None and after_requested is None: right={cm[i] for i in left if i in cm}
    selected={i:j for i,j in cm.items() if i in left and j in right and a.contexts[i]['producer'] not in incompatible_producers}
    excluded=[sorted(left-selected.keys()),sorted(right-set(selected.values()))]
    issues=['Static observations only; absence is not proof of removal or behavioural equivalence.']
    if incompatible: issues.append('Incompatible capture: '+', '.join(incompatible))
    if changed: issues.append('Capture selection changed; compare corresponding contexts only.')
    if any(excluded): issues.append('Unmatched or excluded contexts are not compared.')
    # Diagnostics and omitted units are global and cannot safely be attributed to one context.
    degraded = ('degraded_static' in (x['status'], y['status']) or
                x['status'] != y['status'] or
                sorted(x['omitted_units'], key=canonical) != sorted(y['omitted_units'], key=canonical))
    left_unresolved = unresolved_origins(a)
    right_unresolved = unresolved_origins(b)
    unresolved_count_changed = x['coverage'].get('resolution_unresolved', 0) != y['coverage'].get('resolution_unresolved', 0)
    unresolved_totals_match = all(
        sum(origins.values()) == ev.snapshot['coverage'].get('resolution_unresolved', 0)
        for ev, origins in ((a, left_unresolved), (b, right_unresolved))
    )
    candidate_unscoped = any(not file or not context for file, context, _ in right_unresolved)
    global_warning = (degraded or x['diagnostics'] != y['diagnostics'] or
                      any(x['coverage'].get(k, 0) != y['coverage'].get(k, 0)
                          for k in ('reference_sites_unresolved', 'destination_without_source', 'origin_without_source')) or
                      candidate_unscoped or (unresolved_count_changed and not unresolved_totals_match))
    scoped = all('captures' in p for s in (x,y) for p in s['producers'].values())
    affected_producers = []
    if scoped:
        # Capture-level reports preserve the origin of diagnostics and omissions.
        # Unscoped evidence and inconsistent totals still require a global warning.
        global_warning = candidate_unscoped or (unresolved_count_changed and not unresolved_totals_match)
        def signature(report):
            return (report['status'], sorted(report['omitted_units'],key=canonical), report['diagnostics'],
                    tuple(report['coverage'].get(k) for k in
                          ('reference_sites_unresolved','destination_without_source','origin_without_source')))
        for p in sorted(x['producers'].keys() & y['producers'].keys()):
            u,v=x['producers'][p]['captures'],y['producers'][p]['captures']
            if u.keys()!=v.keys() or any(signature(u[k])!=signature(v[k]) or
                    'degraded_static' in (u[k]['status'],v[k]['status']) for k in u.keys() & v.keys()):
                affected_producers.append(p)
    # Boundary evidence depends on the resolver and on both language producers,
    # not merely the context which owns the invoking source.
    brx,bry=x.get('boundary_resolution',{}),y.get('boundary_resolution',{})
    boundary_warnings={}
    for name in sorted(brx.keys() | bry.keys()):
        u,v=brx.get(name),bry.get(name)
        reasons=[]
        if not u or not v or (u['version'],u['producers'])!=(v['version'],v['producers']):
            reasons.append('resolver unavailable or incompatible')
        else:
            if any(u['coverage'][k]!=v['coverage'][k] for k in ('indirect','unresolved')):
                reasons.append('resolver coverage changed')
            deps=set(u['producers']) | set(v['producers'])
            if deps & (incompatible_producers | set(affected_producers)):
                reasons.append('dependent producer coverage or compatibility changed')
        if reasons:
            boundary_warnings[name]=reasons
    warning = global_warning or unresolved_count_changed or bool(affected_producers) or bool(boundary_warnings)
    if affected_producers: issues.append('Producer coverage changed or degraded: '+', '.join(affected_producers))
    if boundary_warnings: issues.append('Boundary observations qualified: '+', '.join(boundary_warnings))
    if warning: issues.append('Coverage or diagnostics changed; missing observations are not verified removals.')
    status='incompatible' if incompatible and not selected else 'not-comparable' if not selected else 'partial' if any(excluded) or changed or warning or incompatible else 'equivalent-observed-configuration'
    return selected,dict(status=status,selection_changes=changed,excluded_before=excluded[0],excluded_after=excluded[1],
        incompatible_fields=incompatible,coverage_warning=warning,global_coverage_warning=global_warning,degraded_capture=degraded,limitations=issues,
        **({'producer_coverage_warnings':affected_producers} if scoped else {}),
         **({'boundary_resolution_warnings':boundary_warnings} if brx or bry else {}),
        before={k:(sorted(x[k],key=canonical) if k=='omitted_units' else x[k]) for k in ('status','coverage','diagnostics','omitted_units')},after={k:(sorted(y[k],key=canonical) if k=='omitted_units' else y[k]) for k in ('status','coverage','diagnostics','omitted_units')}), right_unresolved


def unresolved_origins(ev):
    return Counter((r['from_file'], r['context'], r['kind'])
                   for r in ev.snapshot['relationships'] if r['resolution'] == 'unresolved')


def inventory(a,b,fm,amb):
    uncertain_a={i for r in amb for i in r['before']}; uncertain_b={i for r in amb for i in r['after']}
    def side(ev,i):
        if i is None:return None
        f=ev.files[i]
        return dict(id=i,path=f['path'],sha256=f['sha256'],bytes=f['bytes'],lines=ev.loc(i) if i in ev.paths else None,
                    available=f['available'],inventoried=f['inventoried'],generated=f['generated'],roles=classify(f,ev.contexts),referenced=f['referenced'])
    rows=[]
    def add(i,j):
        x,y=side(a,i),side(b,j)
        if x and y:
            status='relocation-candidate' if i!=j else 'unknown-content' if x['sha256'] is None or y['sha256'] is None else 'unchanged' if x['sha256']==y['sha256'] else 'modified'
        else:status='ambiguous' if i in uncertain_a or j in uncertain_b else 'removed' if x else 'added'
        changes=[k for k in ('available','inventoried','generated','roles','referenced') if x and y and x[k]!=y[k]]
        rows.append(dict(before=x,after=y,status=status,metadata_changes=changes))
    for i,f in sorted(a.files.items()):
        if f['workspace']:add(i,fm.get(i))
    mapped=set(fm.values())
    for j,f in sorted(b.files.items()):
        if f['workspace'] and j not in mapped:add(None,j)
    return rows


def entities_correspond(a,b,fm,cm):
    def key(e,ev,side):
        i=site_file(e['source']); m=ev.modules.get(e['module']); c=e['context']
        if i is None or c is None or not e['name'] or i not in ev.paths:return None
        if side==0:
            if i not in fm or c not in cm:return None
            i,c=fm[i],cm[c]
        elif c not in mapped_contexts or i not in mapped_files:return None
        # Span offsets are not historical identity. Expanded definitions lack reliable ownership.
        if 'file' not in e['source']:return None
        return (i,c,tuple(m['path']) if m else (),e['kind'],e.get('qualified') or e['name'])
    mapped_contexts=set(cm.values()); mapped_files=set(fm.values())
    # Even identical canonical IDs are not sufficient for ambiguous same-name entities after edits.
    return unique_pairs(a.entities,b.entities,lambda e:key(e,a,0),lambda e:key(e,b,1))


def pair_changes(a,b,ga,gb,fm,cm,compat,unresolved,ma,mb,sides=None,all_contexts=None):
    reverse={j:i for i,j in fm.items()}; cr={j:i for i,j in cm.items()}
    def normalize(p,side):return tuple(('before',i) if side==0 else ('before',reverse[i]) if i in reverse else ('after',i) for i in p)
    def collect(g,m,side):
        out={}
        for e in g['edges']:
            p=(e['source'],e['target'])
            if sides:
                l,r=sides[side]
                if not ((p[0] in l and p[1] in r) or (p[1] in l and p[0] in r)):continue
            elif not set(p)&m:continue
            out[normalize(p,side)]=e
        return out
    x,y=collect(ga,ma,0),collect(gb,mb,1)
    def composition(ev,e,side):
        counts=Counter()
        for i in e['evidence'] if e else ():
            r=ev.relations[i]; counts[r['kind'],r['resolution'],r['context'] if side==0 else cr[r['context']]]+=1
        return counts
    def describe(ev,e):
        if not e:return None
        return dict(files=[e['source'],e['target']],paths=[ev.files[i]['path'] for i in (e['source'],e['target'])],
                    composition=dict(sorted(Counter(ev.relations[i]['kind'] for i in e['evidence']).items())),records=len(e['evidence']),evidence=e['evidence'])
    destination_contexts = all_contexts if all_contexts is not None else cm
    destination_reverse = set(destination_contexts.values())
    def boundary_flags(ev,edge,side):
        flags=set()
        for ident in edge['evidence'] if edge else ():
            r=ev.relations[ident]
            evidence=r['evidence']
            name=evidence.get('metadata',{}).get('boundary_resolver')
            if not name:
                continue
            flags.update(name+': '+reason for reason in compat.get('boundary_resolution_warnings',{}).get(name,()))
            contexts={ref['id'] for key,ref in evidence.get('references',{}).items()
                      if key.startswith('destination_context_') and ref['table']=='contexts'}
            if r['target'] and ev.entities[r['target']]['context']:
                contexts.add(ev.entities[r['target']]['context'])
            if contexts - (destination_contexts.keys() if side==0 else destination_reverse):
                flags.add(name+': destination context correspondence unavailable')
        return flags
    rows=[]
    for p in sorted(x.keys()|y.keys()):
        u,v=x.get(p),y.get(p); cu,cv=composition(a,u,0),composition(b,v,1)
        boundary = (boundary_flags(a,u,0) | boundary_flags(b,v,1)
                    if a.snapshot.get('boundary_resolution') or b.snapshot.get('boundary_resolution') else set())
        status='retained' if u and v and cu==cv else 'composition-changed' if u and v else 'observed-addition' if v else 'observed-removal'
        if status == 'retained':
            # Each side's directed pair and projection recover the original evidence.
            rows.append(dict(status=status, before=dict(files=[u['source'], u['target']]),
                             after=dict(files=[v['source'], v['target']]),
                             **({'limitations':sorted(boundary)} if boundary else {})))
            continue
        flags=list(boundary)
        if compat['global_coverage_warning']:
            flags.append('global coverage changed')
        elif u and any(count > cv[key] and (fm.get(u['source']), cm[key[2]], key[0]) in unresolved
                       for key, count in cu.items()):
            flags.append('candidate origin has unresolved observations of this kind')
        for producer in sorted({a.contexts[k[2]]['producer'] for k in cu.keys() | cv.keys()} & set(compat.get('producer_coverage_warnings',()))):
            flags.append('producer coverage changed: '+producer)
        if any(side=='after' or i not in fm for side,i in p):flags.append('endpoint correspondence unavailable')
        for side,i in p:
            if side!='before' or i not in fm:continue
            j=fm[i]; old,new=a.files[i],b.files[j]
            if {cm[c] for c in old['active_contexts'] if c in cm}!={c for c in new['active_contexts'] if c in cr}: flags.append('active membership changed')
            for c in set(a.coverage.get(i,{}))&cm.keys():
                before=a.coverage[i][c]; after=b.coverage.get(j,{}).get(cm[c])
                if after is None or any(k in before and (k not in after or after[k]>before[k]) for k in ('unresolved','diagnostic_count')) or (old['sha256']==new['sha256'] and 'considered' in before and ('considered' not in after or after['considered']<before['considered'])):flags.append('endpoint coverage degraded')
        if status=='observed-removal' and flags:status='no-longer-observed'
        rows.append(dict(status=status,before=describe(a,u),after=describe(b,v),limitations=sorted(set(flags)),
            before_composition=[dict(kind=k[0],resolution=k[1],baseline_context=k[2],count=n) for k,n in sorted(cu.items())],
            after_composition=[dict(kind=k[0],resolution=k[1],baseline_context=k[2],count=n) for k,n in sorted(cv.items())]))
    return rows


def entity_changes(a,b,em,cm,params,ma,mb,sides):
    """Grouped observations only, with both endpoints corresponding; no occurrence matching."""
    er={j:i for i,j in em.items()}; cr={j:i for i,j in cm.items()}
    def collect(ev,side,m):
        projection, _, allowed = selection(ev.snapshot, params['lens'],
                                           list(cm if side == 0 else cm.values()), params['kinds'])
        selected_scope = dict(members=m, entity=None, sides=sides[side] if sides else None)
        out=defaultdict(list); unavailable=0
        for r in retrieve_records(ev, selected_scope, projection, allowed):
            own,tgt=r['owner'],r['target']; mapping=em if side==0 else er
            if own not in mapping or tgt not in mapping:unavailable+=1;continue
            key=(own if side==0 else er[own],tgt if side==0 else er[tgt],r['context'] if side==0 else cr[r['context']],r['kind'],r['resolution'])
            out[key].append(r['id'])
        return out,unavailable
    x,ux=collect(a,0,ma); y,uy=collect(b,1,mb)
    rows=[]
    for k in sorted(x.keys()|y.keys()):
        u,v=sorted(x.get(k,())),sorted(y.get(k,()))
        if len(u)==len(v):continue
        rows.append(dict(before_owner=k[0],after_owner=em[k[0]],before_target=k[1],after_target=em[k[1]],before_context=k[2],after_context=cm[k[2]],kind=k[3],resolution=k[4],before_evidence=u,after_evidence=v))
    return dict(changed_groups=rows,unmatched_before_records=ux,unmatched_after_records=uy,limitation='Only uniquely corresponding captured definitions by file, module, name and kind; enclosing associated-item ownership is not captured. Grouped counts do not prove occurrence continuity or equivalence.')


def measurements(ix,ev,m):
    from measure import locality_scalars
    r=scope(ix,m)
    # Shared measurement definitions; do not duplicate edge lists in the comparison.
    return {k:r[k] for k in ('source_lines','unavailable_source_files','statuses','internal_directed','incoming_directed','outgoing_directed','distinct_external_files','cohesion','conductance','boundary_concentration','relationship_composition')} | dict(files=len(m),source_bytes=sum(ev.files[i]['bytes'] for i in m if ev.files[i]['bytes'] is not None),reciprocal_pairs=len(r['reciprocal_file_pairs'])) | locality_scalars(r)


def overlap(before,after,fm):
    x={i:c['id'] for c in before for i in c['members']}; y={i:c['id'] for c in after for i in c['members']}
    sizes_a={c['id']:len(c['members']) for c in before}; sizes_b={c['id']:len(c['members']) for c in after}
    counts=Counter((v,y[fm[i]]) for i,v in x.items() if i in fm and fm[i] in y)
    aa=Counter(k[0] for k in counts); bb=Counter(k[1] for k in counts)
    return dict(overlaps=[dict(before=i,after=j,intersection=n,union=sizes_a[i]+sizes_b[j]-n,retention=n/sizes_a[i],contribution=n/sizes_b[j],jaccard=n/(sizes_a[i]+sizes_b[j]-n),split=aa[i]>1,merge=bb[j]>1) for (i,j),n in sorted(counts.items())],
                no_retained_members=sorted(sizes_a.keys()-aa.keys()),no_baseline_members=sorted(sizes_b.keys()-bb.keys()),
                before_members={c['id']:c['members'] for c in before},after_members={c['id']:c['members'] for c in after})


def compare(before,after,*,lens=None,contexts=None,kinds=None,files=(),community=None,seam=None,island=None,before_analysis=None,after_analysis=None,before_audit=None,level=None,rediscover=False):
    from analysis import validate_analysis, analyse
    from audit import validate_audit, discover, seam_measure
    a,b=Evidence(*before),Evidence(*after); sa,sb=a.snapshot,b.snapshot
    fm,amb=files_correspond(a,b); cm,context_info=contexts_correspond(a,b,fm)
    require(not after_analysis or before_analysis or before_audit,'Candidate analysis requires baseline analysis or audit')
    require(level is None or before_analysis or before_audit,'--level requires baseline analysis')
    if before_audit and not before_analysis:
        cfg=before_audit['analysis_config']; g=project(sa,**cfg['projection']); before_analysis=analyse(sa,g,a.paths,cfg['resolution'],cfg['seed'])
    if before_analysis:
        require(lens is None and contexts is None and kinds is None,'Baseline analysis fixes projection')
        g=validate_analysis(sa,a.paths,before_analysis)
        if before_audit:validate_audit(sa,a.paths,before_analysis,g,before_audit)
        params=g['parameters']
    else:params,_,_=selection(sa,lens or 'combined',contexts,kinds)
    if after_analysis:validate_analysis(sb,b.paths,after_analysis)
    if level is not None:require(0<=level<len(before_analysis['levels']),'Invalid baseline partition level')
    selected,compat,unresolved=compatibility(a,b,cm,params['contexts'])
    ga=project(sa,params['lens'],list(selected),params['kinds'],evidence=a); gb=project(sb,params['lens'],list(selected.values()),params['kinds'],evidence=b)
    xa,xb=prepare(sa,ga,a.paths,a),prepare(sb,gb,b.paths,b)
    wa,wb=set(ga['nodes']),set(gb['nodes']); sides=None; sc=None
    if seam and before_audit is None:
        require(before_analysis is not None,'Seam needs baseline analysis or audit')
        before_audit=discover(sa,a.paths,before_analysis,g,level=level,method='seams',order='boundary_directed')
    if files or community or seam or island:
        sc=resolve(a,files=files,community=community,seam=seam,island=island,analysis=before_analysis,audit=before_audit,level=level)
        ma=sc['members']; mb={fm[i] for i in ma if i in fm and fm[i] in wb}
        if sc['sides']:sides=(sc['sides'],tuple({fm[i] for i in s if i in fm and fm[i] in wb} for s in sc['sides']))
    else:ma,mb=wa,wb
    inv=inventory(a,b,fm,amb)
    scoped=[r for r in inv if (r['before'] and r['before']['id'] in ma) or (r['after'] and r['after']['id'] in mb)]
    semantic=bool(selected)
    require(not rediscover or before_analysis is not None,'Rediscovery requires baseline analysis')
    pairs=pair_changes(a,b,ga,gb,fm,selected,compat,unresolved,ma,mb,sides,all_contexts=cm) if semantic else []
    em,eamb=entities_correspond(a,b,fm,selected)
    entity=entity_changes(a,b,em,selected,params,ma,mb,sides) if semantic else None
    def measure(ix,ev,m):
        r=measurements(ix,ev,m)
        if not semantic:
            r={k:v for k,v in r.items() if k in ('files','source_lines','source_bytes','unavailable_source_files')}
        return r
    def both(m,n):return dict(before=measure(xa,a,m),after=measure(xb,b,n))
    status_changes = []
    if semantic:
        for i, j in fm.items():
            if i not in ma or j not in mb:
                continue
            old, new = ga['nodes'][i], gb['nodes'][j]
            mapped = {selected[c] for c in old['active_contexts']}
            if (old['status'], old['isolated'], mapped) != (new['status'], new['isolated'], set(new['active_contexts'])):
                status_changes.append(dict(before=i, after=j, before_status=old['status'],
                                           after_status=new['status'], before_isolated=old['isolated'],
                                           after_isolated=new['isolated'],
                                           before_contexts=old['active_contexts'], after_contexts=new['active_contexts']))
    workspace = both(wa, wb)
    fixed = both(ma, mb) if sc else workspace
    result=dict(schema=1,before_snapshot=fingerprint(sa),after_snapshot=fingerprint(sb),provenance=[sa.get('provenance'),sb.get('provenance')],capture_selection=[sa['selection'],sb['selection']],projection=params,compared_projection=[ga['parameters'],gb['parameters']],compatibility=compat,context_correspondence=context_info,file_correspondence=fm,file_ambiguities=amb,entity_correspondence=em,entity_ambiguities=eamb,entity_changes=entity,entity_unmatched=dict(before=sorted(a.entities.keys()-em.keys()),after=sorted(b.entities.keys()-set(em.values()))),
        scope=dict(kind=sc['kind'] if sc else 'workspace',id=sc['id'] if sc else None,level=sc['level'] if sc else level,before=sorted(ma),after=sorted(mb),origins=sc['origins'] if sc else [],unmatched_before=sorted(ma-fm.keys())),inventory=inv,scope_inventory_counts=dict(Counter(r['status'] for r in scoped)),dependencies=pairs,status_changes=status_changes,measurements=fixed,workspace=workspace,outside_scope=both(wa-ma,wb-mb),analysis_ids=[digest(before_analysis) if before_analysis else None,digest(after_analysis) if after_analysis else None],audit_id=digest(before_audit) if before_audit else None,community_evolution=None,seam_evolution=None,evolving_islands=None)
    if sides and semantic:
        def boundary(ix,lr):
            l,r=lr; p=[p for p in ix['edges'] if (p[0] in l and p[1] in r) or (p[1] in l and p[0] in r)]
            return seam_measure(ix,p,l,r)
        result['seam_evolution']=dict(kind='fixed-baseline-sides',before=boundary(xa,sides[0]),after=boundary(xb,sides[1]),sides=[[sorted(s) for s in lr] for lr in sides])
    if rediscover:
        if semantic and not compat['excluded_before'] and not compat['degraded_capture']:
            if after_analysis is None:after_analysis=analyse(sb,gb,b.paths,before_analysis['resolution'],before_analysis['seed'])
            result['analysis_ids'][1]=digest(after_analysis)
        else:result['rediscovery_limitation']='Rediscovery withheld: baseline contexts were excluded or capture is degraded'
    if before_analysis and after_analysis:
        from analysis import CONFIG_KEYS
        keys=CONFIG_KEYS
        pa,pb=before_analysis['projection'],after_analysis['projection']
        ca=set(a.contexts if pa['contexts'] is None else pa['contexts']); cb=set(b.contexts if pb['contexts'] is None else pb['contexts'])
        compatible=semantic and not compat['degraded_capture'] and ca<=selected.keys() and {selected[i] for i in ca}==cb and all(before_analysis[k]==after_analysis[k] for k in keys) and all(pa[k]==pb[k] for k in ('lens','kinds'))
        la= sc['level'] if sc and sc['level'] is not None else level if level is not None else len(before_analysis['levels'])-1
        lb=la if level is not None or (sc and sc['level'] is not None) else len(after_analysis['levels'])-1
        if compatible and 0<=la<len(before_analysis['levels']) and 0<=lb<len(after_analysis['levels']):
            result['community_evolution']=dict(status='overlap-not-architectural-proof',coverage_warning=compat['coverage_warning'],levels=[la,lb],**overlap(before_analysis['levels'][la]['communities'],after_analysis['levels'][lb]['communities'],fm))
        else:result['community_evolution']=dict(status='not-comparable',reason='Analysis projection, context selection, capture coverage, partition configuration or level differs')
    if result['community_evolution'] and result['community_evolution']['status']!='not-comparable':
        from audit import seams as discover_seams
        la,lb=result['community_evolution']['levels']
        def seam_rows(ix,analysis,level):
            p=analysis['levels'][level]; ident=[analysis['projection'],level,sorted(c['id'] for c in p['communities'])]
            return discover_seams(ix,p,None,ident)
        u,v=seam_rows(xa,before_analysis,la),seam_rows(xb,after_analysis,lb)
        # Directed edge membership overlap, not label or persistent seam identity.
        rev={j:i for i,j in fm.items()}
        own={(i,j):s['id'] for s in u for i,j in s['file_edges']}
        counts=Counter((own[rev[i],rev[j]],s['id']) for s in v for i,j in s['file_edges'] if i in rev and j in rev and (rev[i],rev[j]) in own)
        result['evolving_seams']=dict(before=u,after=v,overlaps=[dict(before=i,after=j,retained_directed_pairs=n) for (i,j),n in sorted(counts.items())],limitation='Independent partitions; overlap does not establish boundary continuity.')
    if rediscover and island:
        cfg=before_audit['parameters']; origins=sc['origins']; seed=cfg['seed']
        comparable=(result['community_evolution'] and result['community_evolution']['status']!='not-comparable' and not result.get('rediscovery_limitation'))
        method=cfg['method']; new_seed=None; can=False
        if comparable and method=='file' and seed in fm:
            can=True;new_seed=fm[seed]
        elif comparable and method=='community':
            # Rerun the exact policy, report overlap with the original island without choosing a successor.
            can=True
        elif comparable and method=='seam':
            original=next((s for s in before_audit['seams'] if s['id']==seed),None)
            if original:
                part=before_analysis['levels'][sc['level']]['communities']; groups={c['id']:set(c['members']) for c in part}
                mapped=[{fm[i] for i in groups[c] if i in fm} for c in original['communities']]
                nextpart=after_analysis['levels'][sc['level']]['communities']
                exact=[next((c['id'] for c in nextpart if set(c['members'])==m),None) for m in mapped]
                if all(exact) and len(set(exact))==2 and all(len(m)==len(groups[c]) for m,c in zip(mapped,original['communities'])):
                    rows=result.get('evolving_seams',{}).get('after',[])
                    matches=[s for s in rows if set(s['communities'])==set(exact)]
                    if len(matches)==1:can=True;new_seed=matches[0]['id']
        if can:
            ag=project(sb,**after_analysis['projection']); r=discover(sb,b.paths,after_analysis,ag,level=sc['level'],**(cfg|{'seed':new_seed}))
            rows=[dict(id=i['id'],members=i['members'],intersection=len(set(i['members'])&mb),measurement=i['measurement'],origins=i['origins']) for i in r['islands'] if set(i['members'])&mb or method=='file']
            result['evolving_islands']=dict(status='rediscovered',audit_id=digest(r),parameters=r['parameters'],islands=rows,total_candidate_islands=len(r['islands']),limitation='Membership overlap is descriptive; no historical island identity is assigned.')
        else:result['evolving_islands']=dict(status='not-rediscovered',reason=result.get('rediscovery_limitation','Seed removed, ambiguous, or corresponding seam boundary/configuration not established.'),origins=origins)
    if semantic and before_audit and before_audit['measurement_projection']!=params:
        # Enrichment is explicitly separate from the discovery projection.
        mp=before_audit['measurement_projection']
        eg0=project(sa,mp['lens'],list(selected),mp['kinds'],evidence=a)
        eg1=project(sb,mp['lens'],list(selected.values()),mp['kinds'],evidence=b)
        ex0,ex1=prepare(sa,eg0,a.paths,a),prepare(sb,eg1,b.paths,b)
        result['enrichment']=dict(projection=[eg0['parameters'],eg1['parameters']],measurements=dict(before=measurements(ex0,a,ma),after=measurements(ex1,b,mb)),dependencies=pair_changes(a,b,eg0,eg1,fm,selected,compat,unresolved,ma,mb,sides))
        if sides:result['enrichment']['boundary']=dict(before=boundary(ex0,sides[0]),after=boundary(ex1,sides[1]))
    pa=(sa.get('provenance') or {}).get('inputs'); pb=(sb.get('provenance') or {}).get('inputs')
    result['input_changes']=None if pa is None or pb is None else dict(added=sorted(pb.keys()-pa.keys()),removed=sorted(pa.keys()-pb.keys()),modified=sorted(k for k in pa.keys()&pb.keys() if pa[k]!=pb[k]))
    if result['community_evolution'] and result['community_evolution']['status']!='not-comparable' and community:
        evolution=result['community_evolution'];ids={r['after'] for r in evolution['overlaps'] if r['before']==sc['id']}
        result['evolving_communities']=[dict(id=i,measurement=measure(xb,b,set(evolution['after_members'][i]))) for i in sorted(ids)]
    # Source size totals are captured-byte sums, not an assertion that missing files are empty.
    def deltas(pair):
        u,v=pair['before'],pair['after']; out={}
        for k in sorted(u.keys()&v.keys()):
            if type(u[k]) not in (int,float) or type(v[k]) not in (int,float):continue
            if k in ('source_bytes','source_lines') and (u['unavailable_source_files'] or v['unavailable_source_files']):continue
            out[k]=dict(absolute=v[k]-u[k],relative=(v[k]-u[k])/u[k] if u[k] else None)
        return out
    result['measurement_deltas']={k:deltas(result[k]) for k in ('measurements','workspace','outside_scope')}
    result['comparison_id']=digest(result)
    return result


def briefing(result,before,after,*,detail='briefing',format='markdown',budget=4096,related=None):
    """Use the context renderer's atomic byte budgeting and omission accounting."""
    a,b=Evidence(*before),Evidence(*after)
    changes=[r for r in result['dependencies'] if r['status']!='retained']
    if related:
        # Match on either originating side, reject ambiguous selectors on each side.
        query=related.replace('\\','/').removeprefix('./')
        found=set()
        for ev in (a,b):
            candidates=[i for i,f in ev.files.items() if f['workspace'] and query in (i,f['path'],ev.path(i))]
            if not candidates:candidates=[i for i,f in ev.files.items() if f['workspace'] and ev.path(i).endswith('/'+query)]
            require(len(candidates)<=1,'Ambiguous related file: '+related);found.update(candidates)
        require(found,'Unknown related file: '+related)
        fm=result['file_correspondence'];found |= {j for i,j in fm.items() if i in found} | {i for i,j in fm.items() if j in found}
        changes=[r for r in changes if any(v and set(v['files'])&found for v in (r['before'],r['after']))]
    compat=result['compatibility']; counts=Counter(r['status'] for r in result['dependencies'])
    metrics = ('files', 'source_lines', 'unavailable_source_files', 'source_bytes', 'internal_directed')
    if result['scope']['kind'] != 'workspace':
        metrics += ('incoming_directed', 'outgoing_directed', 'distinct_external_files',
                    'conductance', 'cohesion', 'boundary_concentration', 'boundary_files', 'consumed_entities', 'combined_2hop_lines', 'combined_2hop_unavailable')
    measurements = result['measurements']
    meta=dict(before=result['before_snapshot'],after=result['after_snapshot'],scope=result['scope']['kind'],lens=result['projection']['lens'],comparability=compat['status'],limitations=compat['limitations'],contexts=dict(matched=len(result['compared_projection'][0]['contexts']),excluded_before=len(compat['excluded_before']),excluded_after=len(compat['excluded_after'])),source=result['scope_inventory_counts'],pairs=dict(sorted(counts.items())),measurements={k:[result['measurements'][side].get(k) for side in ('before','after')] for k in metrics if k in measurements['before']},measurement_order='before, after',retrieval='--detail evidence [--related-file PATH]; --detail complete --output FILE. Evidence IDs refer to the originating snapshots.')
    if result['scope']['id']:meta['scope_id']=result['scope']['id']
    if result['scope']['kind']=='file':meta['file']=[a.path(result['scope']['before'][0]),b.path(result['scope']['after'][0]) if result['scope']['after'] else None]
    if result['projection']['kinds'] is not None:meta['kinds']=result['projection']['kinds']
    if compat['selection_changes']:meta['capture_changed']=sorted(compat['selection_changes'])
    meta['contexts']['dependency_changes']=sum(r['dependency_changed'] for r in result['context_correspondence']['pairs'])
    if result['scope']['kind']!='workspace':
        meta['outside_lines']={k:v['source_lines'] for k,v in result['outside_scope'].items()}
        meta['outside_unavailable']={k:v['unavailable_source_files'] for k,v in result['outside_scope'].items()}
    if related:meta['related_file']=related
    meta['selected_changed_pairs']=len(changes)
    if result.get('rediscovery_limitation'):meta['rediscovery_limitation']=result['rediscovery_limitation']
    if result['community_evolution']:
        c=result['community_evolution'];meta['communities']=dict(status=c['status'],overlaps=len(c.get('overlaps',[])))
    if result['seam_evolution']:
        s=result['seam_evolution'];meta['boundary']={k:{t:s[k][t] for t in ('directed_count','directional_imbalance','boundary_concentration')} for k in ('before','after')}
    if result['evolving_islands']:meta['rediscovery']=result['evolving_islands']['status']
    if 'enrichment' in result:meta['enrichment']={'lens':result['enrichment']['projection'][0]['lens'],'changed_pairs':sum(r['status']!='retained' for r in result['enrichment']['dependencies'])}
    if result.get('evolving_communities') is not None:meta['overlapping_candidate_communities']=len(result['evolving_communities'])
    member_a=set(result['scope']['before']);member_b=set(result['scope']['after'])
    def shortside(v):return [p.removeprefix('workspace/') for p in v['paths']] if v else None
    aliases=path_aliases([p for r in changes for v in (r['before'],r['after']) if v for p in shortside(v)],reserved=[ev.path(i) for ev in (a,b) for i in ev.files]) if format=='markdown' else {}
    if aliases:meta['path_aliases']=aliases
    def pair_entry(r):
        u,v=r['before'],r['after']; p=shortside(v or u)
        e=dict(type='dependency',status=r['status'],paths=p,before=u['composition'] if u else {},after=v['composition'] if v else {},limitations=r['limitations'])
        if u and v and shortside(u)!=p:e['before_paths']=shortside(u)
        return e
    def records(r):return sum(v['records'] for v in (r['before'],r['after']) if v)
    def pair_direction(row):
        side = 'after' if row['after'] else 'before'
        origin, target = row[side]['files']
        members = member_b if side == 'after' else member_a
        if origin in members and target in members:
            return 'internal'
        return 'outgoing' if origin in members else 'incoming'

    # Breadth before detail: alternate observation types and boundary directions.
    def entries():
        queues=defaultdict(list)
        for n,r in sorted(enumerate(changes),key=lambda nr:shortside(nr[1]['after'] or nr[1]['before'])):
            queues[(pair_direction(r), r['status'])].append((n,r))
        for n,r in interleave([queues[k] for k in sorted(queues)]):
            e=pair_entry(r)
            e['_pair']=n
            yield e,records(r),False
        for r in result['inventory']:
            x,y=r['before'],r['after']
            if not ((x and x['id'] in member_a) or (y and y['id'] in member_b)):continue
            if related and not any(v and v['id'] in found for v in (x,y)):continue
            if r['status']=='unchanged' and not r['metadata_changes']:continue
            yield dict(type='file',status=r['status'],before=x['path'] if x else None,after=y['path'] if y else None,lines=[x['lines'] if x else None,y['lines'] if y else None],metadata_changes=r['metadata_changes']),0,False
        for row in result['status_changes']:
            if related and not {row['before'],row['after']}&found:continue
            yield dict(type='activity',path=b.path(row['after']),before=row['before_status'],after=row['after_status'],note='Selected projection activity or membership changed'),0,False
        if detail=='evidence':
            from context import grouped
            for side,ev in (('before',a),('after',b)):
                params=result['compared_projection'][0 if side=='before' else 1]; _,_,allowed=selection(ev.snapshot,**params)
                refs=short_ids(ev.relations); er=short_ids(ev.entities); cr=short_ids(ev.contexts)
                members=member_a if side=='before' else member_b
                sc=dict(members=members,entity=None,sides=None)
                for n,r in enumerate(changes):
                    v=r[side]
                    if not v:continue
                    rows=[ev.relations[i] for i in v['evidence']]
                    for entry,count in grouped(ev,rows,sc,params,allowed,er,cr,refs):
                        entry['_pair']=n;entry['side']=side
                        yield entry,count,False
        if detail=='evidence' and result['entity_changes']:
            for row in result['entity_changes']['changed_groups']:
                owner=a.entities[row['before_owner']];target=a.entities[row['before_target']]
                if related and not {site_file(e['source']) for e in (owner,target)}&found:continue
                yield dict(type='entity-change',owner=a.qualified(owner),target=a.qualified(target),kind=row['kind'],resolution=row['resolution'],counts=[len(row['before_evidence']),len(row['after_evidence'])],before_example=next(iter(row['before_evidence']),None),after_example=next(iter(row['after_evidence']),None)),0,False
        if result['community_evolution']:
            for row in result['community_evolution'].get('overlaps',[]):
                if row['jaccard']!=1:yield dict(type='transition',**row),0,False
    def md(e):
        if e['type']=='dependency':return '- '+safe(' → '.join(shorten(p,aliases) for p in e['paths']))+': '+e['status']+(' (before '+safe(' → '.join(shorten(p,aliases) for p in e['before_paths']))+')' if 'before_paths' in e else '')+'; '+compact(e['before'])+' → '+compact(e['after'])+(' ['+'; '.join(e['limitations'])+']' if e['limitations'] else '')+'\n'
        if e['type']=='file':return '- '+e['status']+': '+safe(e['before'] or '—')+' → '+safe(e['after'] or '—')+'; lines '+compact(e['lines'])+'\n'
        if e['type']=='evidence':
            from context import entry_md
            return e['side']+': '+entry_md(e,aliases=aliases)
        return '- '+compact(e)+'\n'
    return render(meta,entries(),sum(map(records,changes)),format=format,budget=budget,heading='# Gordian comparison',markdown_entry=md)
