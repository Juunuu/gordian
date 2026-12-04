"""Stateless, byte-bounded engineering retrieval over canonical evidence."""
from collections import Counter, defaultdict, deque
import json
import re
from common import require
from evidence import Evidence
from graph import selection, matches, context_label, workspace_pair, file_status
from snapshot import site_file, fingerprint, digest
from roles import classify
from naming import composition, module_paths


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def pick(rows, selector, kind):
    found=[r for r in rows if selector in (r['id'],r.get('tag'))]
    require(len(found)==1, 'Unknown or ambiguous '+kind+': '+selector)
    return found[0]


def resolve(ev, *, files=(), symbol=None, community=None, seam=None, island=None,
            analysis=None, audit=None, level=None):
    require(sum(bool(x) for x in (files or symbol,community,seam,island))==1,
            'Select files/symbol, community, seam or island')
    partition=None
    if analysis is not None:
        level=(audit['level'] if audit else len(analysis['levels'])-1) if level is None else level
        require(0<=level<len(analysis['levels']) and (not audit or level==audit['level']), 'Invalid partition level')
        partition=analysis['levels'][level]
    else: require(level is None,'--level requires analysis')
    members={ev.resolve_file(f) for f in files}; entity=None; sides=None; label=None; ident=None; architectural=None; side_labels=None; origins=[]; tag=None
    if symbol:
        entity=ev.resolve_entity(symbol,members or None)
        members={site_file(entity['source'])}; kind='symbol'; ident=entity['id']
    elif community:
        require(partition is not None,'Community requires --analysis or --audit')
        row=pick(partition['communities'],community,'community'); kind='community'
    elif seam:
        require(audit is not None and partition is not None,'Seam requires an audit or analysis')
        row=pick(audit['seams'],seam,'seam'); kind='seam'
        cs={c['id']:set(c['members']) for c in partition['communities']}
        sides=tuple(cs[i] for i in row['communities'])
        side_labels=[dict(id=c['id'],label=c['label']) for i in row['communities'] for c in partition['communities'] if c['id']==i]
    elif island:
        require(audit is not None,'Island requires --audit')
        row=pick(audit['islands'],island,'island'); kind='island'
    else: kind='file' if len(members)==1 else 'files'
    if kind in ('community','seam','island'):
        members=set(row['members']); label=row['label']; ident=row['id']; tag=row['tag']
        if kind=='island': origins=row['origins']
        m=(row['discovery'] or row['measurement']) if kind=='island' else row
        architectural={k:m[k] for k in ('source_lines','internal_directed','incoming_directed','outgoing_directed','directed_count','distinct_external_files','cohesion','conductance','boundary_concentration','directional_imbalance') if k in m}
    if architectural is not None and 'locality' in m:
        from measure import locality_scalars
        local = locality_scalars(m)
        # Compact enough for the default byte-bounded briefing.
        architectural.update({k:local[k] for k in ('boundary_files','consumed_entities','combined_2hop_lines','combined_2hop_unavailable')})
    require(bool(members),'Empty selection')
    return dict(kind=kind,members=members,entity=entity,sides=sides,label=label,id=ident,
                partition=partition,level=level,architectural=architectural,side_labels=side_labels,origins=origins,tag=tag)


def retrieve_records(ev, scope, params, allowed, *, related=None, ids=None):
    sides=scope['sides']; members=scope['members']; entity=scope['entity']
    rows=ev.touching(set.union(*sides) if sides else members,entity['id'] if entity else None)
    result=[]; selected=set(params['contexts'] or ())
    for r in rows:
        if not matches(r,params,allowed,selected): continue
        a,b=r['from_file'],r['to_file']
        if sides and not ((a in sides[0] and b in sides[1]) or (a in sides[1] and b in sides[0])): continue
        if related is not None and related not in (a,b): continue
        if ids is not None and r['id'] not in ids: continue
        result.append(r)
    return result


def change_candidates(ev, scope, rows, params, change):
    """Potential investigation candidates, not a prediction of required edits."""
    from measure import LOCALITY_HOPS
    from graph import project
    require(change in ('implementation','interface','contract'), 'Unknown change scenario')
    require(not scope['sides'], 'Change scope requires files, symbol, community or island')
    members = scope['members']
    candidates = defaultdict(dict)
    consumers = set()
    for r in rows:
        if not workspace_pair(r, ev.files):
            continue
        a,b = r['from_file'],r['to_file']
        d = direction(r,scope)
        if d == 'outgoing' and b not in members:
            candidates[b]['dependency_contract'] = 1
        if change != 'implementation' and d == 'incoming' and a not in members:
            candidates[a]['potential_consumer'] = 1
            consumers.add(a)
    if change == 'contract' and consumers:
        graph = project(ev.snapshot, **params, evidence=ev)
        predecessors = defaultdict(set)
        for e in graph['edges']:
            predecessors[e['target']].add(e['source'])
        seen = set(members) | consumers
        frontier = consumers
        for hop in range(2, LOCALITY_HOPS + 1):
            frontier = {a for b in frontier for a in predecessors[b]} - seen
            for a in frontier:
                candidates[a]['potential_consumer'] = hop
            seen.update(frontier)
    return [dict(type='change_candidate', path=ev.path(i), roles=candidates[i],
                 source_lines=ev.loc(i) if i in ev.paths else None)
            for i in sorted(candidates, key=lambda i:(min(candidates[i].values()),ev.path(i),i))]


def direction(r,scope):
    if scope['sides']:
        return 'A→B' if r['from_file'] in scope['sides'][0] else 'B→A'
    if scope['entity']:
        a,b=r['owner']==scope['entity']['id'],r['target']==scope['entity']['id']
    else:
        a,b=r['from_file'] in scope['members'],r['to_file'] in scope['members']
    return 'internal' if a and b else 'outgoing' if a else 'incoming'


def short_ids(ids):
    ids=sorted(set(ids)-{None}); n=12
    while len({i[:n] for i in ids})!=len(ids): n+=4
    return {i:i[:n] for i in ids}


EVIDENCE_SCOPES=('workspace','internal','external','runtime','other','all')


def category(r, files):
    """Disjoint presentation categories, independent of lens and scope direction."""
    if workspace_pair(r,files): return 'workspace'
    a,b=r['from_file'],r['to_file']
    if r['resolution'] not in ('resolved','contract') or a is None or b is None: return 'other'
    if a==b and files[a]['workspace']: return 'internal'
    outside=[files[i] for i in (a,b) if not files[i]['workspace']]
    if any(f['scope']=='runtime' for f in outside): return 'runtime'
    return 'external' if outside else 'other'


def pair_order(scope, d, a, b, outside, files):
    return (outside,d=='internal',files[a]['path'] if a else '',files[b]['path'] if b else '',d)


def interleave(queues):
    """One entry per nonempty queue per turn, in canonical queue order."""
    pending=deque(iter(q) for q in queues)
    while pending:
        q=pending.popleft()
        try: item=next(q)
        except StopIteration: continue
        yield item
        pending.append(q)


def ordered_pairs(groups, scope, discovery, kinds, selected, files):
    tiers=defaultdict(lambda:defaultdict(list))
    for key,rs in groups.items():
        d,a,b=key; outside=not any(matches(r,discovery,kinds,selected) for r in rs)
        tiers[outside,d=='internal'][d].append((key,rs))
    for tier,by_direction in sorted(tiers.items()):
        yield from interleave(sorted(items,key=lambda kv:pair_order(scope,*kv[0],tier[0],files)) for _,items in sorted(by_direction.items()))


def grouped(ev, rows, scope, discovery, discovery_kinds, entity_refs, ctx_refs, relationship_refs):
    """Group by exact endpoint identities, origin context and resolution.

    Within each group aggregate locations per kind; identical line lists may
    share display text, not canonical records. Expansion mappings stay labelled.
    """
    groups=defaultdict(list); selected=set(discovery['contexts'] or ())
    for r in rows:
        key=(direction(r,scope),r['from_file'],r['to_file'],r['owner'],r['target'],r['context'],r['resolution'],not matches(r,discovery,discovery_kinds,selected),workspace_pair(r,ev.files))
        groups[key].append(r)
    tiers=defaultdict(lambda:defaultdict(list))
    for key,rs in groups.items():
        d,a,b,_,_,_,_,outside,eligible=key
        tiers[(not eligible if not scope['entity'] else False,outside,d=='internal')][d,a,b].append((key,rs))
    def ordered():
        for tier,by_pair in sorted(tiers.items()):
            pairs=sorted(by_pair,key=lambda p:pair_order(scope,*p,tier[1],ev.files))
            yield from interleave(sorted(by_pair[p],key=lambda kv:(-len(kv[1]),tuple(str(x) for x in kv[0]))) for p in pairs)
    for key,rs in ordered():
        d,a,b,owner,target,ctx,res,outside,eligible=key
        locations=defaultdict(lambda:defaultdict(set))
        counts=Counter()
        for r in rs:
            site=r['site']; literal=ev.literal(site); kind=r['kind']; counts[kind]+=1
            if literal and literal['file'] in ev.paths:
                first,last=ev.lines(literal); path='origin lines' if literal['file']==a else ev.path(literal['file'])
                if site is not literal: path='mapped observation '+path
                locations[kind][path].add(str(first)+(f'–{last}' if first!=last else ''))
            else: locations[kind][ev.where(site)].add('')
        # Exact per-kind line lists remain associated with their kind and context.
        locs=defaultdict(list)
        for kind,paths in sorted(locations.items()):
            loc='; '.join(p+(':'+','.join(sorted(v,key=lambda x:(int(x.split('–')[0]) if x else 0,x))) if v!={''} else '') for p,v in sorted(paths.items()))
            locs[loc].append(kind)
        occurrence_groups=[dict(kinds={k:counts[k] for k in kinds},locations=loc) for loc,kinds in sorted(locs.items())]
        destination_sites={ev.where(ev.entities[target]['source'] or r['target_site']) if target else ev.where(r['target_site']) for r in rs}
        roles=sorted(ev.files[a].get('context_roles',{}).get(ctx,{})) if a in ev.files else []
        boundary=sorted({(r['evidence']['metadata']['boundary_resolver'],name,ev.where(site))
                         for r in rs if r['evidence'].get('metadata',{}).get('boundary_resolver')
                         for name,site in r['evidence'].get('locations',{}).items()})
        yield dict(type='evidence',_pair=(a,b) if eligible else None,direction=d,
                   origin_path=ev.path(a),target_path=ev.path(b),origin_owner=ev.entities[owner]['name'] if owner else None,
                   origin_ref=entity_refs[owner] if owner else None,target_name=ev.entities[target]['name'] if target else None,
                   target_ref=entity_refs[target] if target else None,category=category(rs[0],ev.files),
                   context=ctx_refs.get(ctx,'unscoped'),target_context=ctx_refs.get(ev.entities[target]['context'],'unscoped') if target else None,resolution=res,outside_discovery_selection=outside,
                   graph_eligible=eligible,origin_roles=roles,destination_locations=sorted(destination_sites),
                   occurrence_groups=occurrence_groups,example_id=relationship_refs[rs[0]['id']],records=len(rs),
                   **({'boundary_locations':[dict(mechanism=k,role=n,location=v) for k,n,v in boundary[:8]],
                       'boundary_locations_omitted':max(0,len(boundary)-8)} if boundary else {})),len(rs)


def source_entry(ev, i, start, end, policy):
    data=ev.source(i); require(0<=start<=end<=len(data),'Invalid source range')
    return dict(type='source',policy=policy,path=ev.path(i),bytes=[start,end],
                lines=list(ev.lines(dict(file=i,bytes=[start,end]))),language=ev.files[i]['language'],source=data[start:end].decode(ev.files[i]['encoding'],errors='replace'))


def source_entries(ev, scope, rows, supporting=False):
    members=scope['members']; entity=scope['entity']; primary=defaultdict(list)
    if entity:
        site=entity['source']
        require(site and 'file' in site and site['bytes'] is not None and site['file'] in ev.paths,'Selected entity has no available literal definition; use a file scope')
        primary[site['file']].append(tuple(site['bytes']))
    else:
        for i in sorted(members):
            require(i in ev.paths,'Primary source unavailable: '+ev.path(i))
            primary[i].append((0,len(ev.source(i))))
    for i,ranges in sorted(primary.items()):
        for a,b in ranges: yield source_entry(ev,i,a,b,'primary'),True
    if not supporting: return
    ranges=defaultdict(list); unavailable=set()
    def add(site,definition=False):
        if not site or 'file' not in site or site['bytes'] is None:return
        if site['file'] not in ev.paths:
            unavailable.add(site['file']);return
        i=site['file']; a,b=site['bytes']; data=ev.source(i)
        if not definition:
            # Complete lines, no derived-location guesses; at most one surrounding line each side.
            a=data.rfind(b'\n',0,a)+1; a=data.rfind(b'\n',0,max(0,a-1))+1
            end=data.find(b'\n',max(a,b-1)); end=data.find(b'\n',end+1) if end!=-1 else -1
            b=len(data) if end==-1 else end+1
        ranges[i].append((a,b))
    for r in rows:
        for e in (r['owner'],r['target']):
            if e: add(ev.entities[e]['source'],True)
        add(ev.literal(r['site']))
        add(ev.literal(r['target_site']))
    for i in sorted(unavailable):
        yield dict(type='source_unavailable',path=ev.path(i),policy='supporting',reason='no captured bytes'),False
    for i,rs in sorted(ranges.items()):
        merged=[]
        for a,b in sorted(rs):
            if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else: merged.append((a,b))
        for a,b in merged:
            remaining=[(a,b)]
            for x,y in primary[i]:
                remaining=[p for l,h in remaining for p in ((l,min(h,x)),(max(l,y),h)) if p[0]<p[1]]
            for l,h in remaining: yield source_entry(ev,i,l,h,'supporting excerpt/definition union'),False


def safe(v):
    return str(v).replace('\\','\\\\').replace('\n','\\n').replace('\r','\\r').replace('[','\\[').replace(']','\\]').replace('`','\\`')


def path_aliases(paths, reserved=()):
    """A small deterministic dictionary of repeated physical directory prefixes."""
    counts=Counter(p.rsplit('/',1)[0]+'/' for p in paths if '/' in p)
    # Prefer shared source-directory prefixes over individual directories.
    roots=Counter('/'.join(p.split('/')[:2])+'/' for p in paths if len(p.split('/'))>2)
    counts.update(roots)
    aliases={}
    for prefix,n in sorted(counts.items(),key=lambda x:(-x[1]*len(x[0]),x[0])):
        if len(aliases)==3: break
        if n<2 or len(prefix)<12 or any(prefix.startswith(q) or q.startswith(prefix) for q in aliases): continue
        index=len(aliases)+1
        while any(p.startswith(f'P{index}/') for p in reserved) or f'P{index}/' in aliases.values():index+=1
        aliases[prefix]=f'P{index}/'
    return aliases


def shorten(value, aliases, primary=None):
    if primary and (value==primary or value.startswith(primary+':')):
        return '@'+value[len(primary):]
    for prefix,alias in aliases.items():
        if value.startswith(prefix): return alias+value[len(prefix):]
    return value


def relative_location(value, path):
    if value.startswith(path+':'):
        suffix=value[len(path)+1:]
        return 'L'+suffix if suffix and suffix[0].isdigit() else suffix
    return value


def entry_md(e, primary=None, aliases=None, meta=None):
    aliases=aliases or {}; meta=meta or {}; p=lambda x:shorten(x,aliases,primary)
    t=e['type']
    if t=='source':
        text=e['source']; n=max([2]+[len(x) for x in re.findall(r'`+',text)])+1; fence='`'*n
        return '\n### '+compact({k:v for k,v in e.items() if k!='source'})+'\n'+fence+re.sub(r'[^a-zA-Z0-9_+-]','',e.get('language',''))+'\n'+text+('' if text.endswith('\n') else '\n')+fence+'\n'
    if t=='evidence':
        def endpoint(path,name,ref,unknown):
            return p(path)+('::'+(name or '<unnamed>')+'@'+ref if ref else unknown)
        origin=endpoint(e['origin_path'],e['origin_owner'],e['origin_ref'],'::?owner')
        target=endpoint(e['target_path'],e['target_name'],e['target_ref'],'::?entity')
        # Include per-kind multiplicities even when distinct records share a line.
        loc='; '.join('/'.join(f'{k}({v})' for k,v in g['kinds'].items())+' '+g['locations'].replace('origin lines:', 'L') for g in e['occurrence_groups'])
        selected=meta.get('symbol',{}).get('id','')
        if e['origin_ref'] and selected.startswith(e['origin_ref']):origin='selected symbol'
        if e['target_ref'] and selected.startswith(e['target_ref']):target='selected symbol'
        dest=', '.join(p(relative_location(x,e['target_path'])) for x in e['destination_locations'] if x!='no captured span' and x!=meta.get('symbol',{}).get('definition'))
        flags=[e['context'],e['resolution'] if e['resolution']!='resolved' else '', 'extra' if e['outside_discovery_selection'] else '',e['category'] if not e['graph_eligible'] else '']
        if e['target_context'] and e['target_context']!=e['context']: flags.append('target ctx '+e['target_context'])
        flags.extend(r for r in e['origin_roles'] if r in ('integration-test','test-support'))
        flags.extend(x['role']+' '+x['location'] for x in e.get('boundary_locations',()))
        if e.get('boundary_locations_omitted'):flags.append(str(e['boundary_locations_omitted'])+' additional boundary locations')
        return '- '+safe(f"{e['direction']}: {origin} → {target}; {loc}"+(' → '+dest if dest else '')+'; '+', '.join(x for x in flags if x)+'; #'+e['example_id'])+'\n'
    if t=='dependency':
        n=e['records']; extra=e['outside_discovery']; loc=p(relative_location(e['first_location'],e['origin']))
        desc=f"{e['direction']}: {p(e['origin'])} → {p(e['target'])}; {n-extra}+{extra}"
        if meta.get('scope') in ('file','symbol') or not meta:desc+='; '+', '.join(e['kinds'])+'; '+loc
        return '- '+safe(desc)+'\n'
    if t=='inventory':return '- '+safe(f"{e['category']}: {e['records']} records (occurrences deferred)"+('; '+', '.join(f'{k} {v}' for k,v in e.get('packages',{}).items()) if e.get('packages') else ''))+'\n'
    if t=='symbol':return '- '+safe(f"Symbol {e['name']} ({e['kind']}, {e['ref']}, {e['context']}) — {p(e['definition'])}")+'\n'
    if t=='context':return '- '+safe(f"Context {e['ref']}: {e['label']}")+'\n'
    if t=='file':
        if meta.get('scope') in ('community','seam','island','files'):
            return '- '+safe(f"Primary {p(e['path'])}"+(' ['+e['side']+']' if e.get('side') else '')+('; '+e['projection_status'] if e['projection_status']!='active' else '')+('; source unavailable' if not e['available'] else ''))+'\n'
        return '- '+safe(f"Primary {p(e['path'])}; {e['projection_status']}; "+', '.join(r+' ('+', '.join(b)+')' for r,b in e['role'].items())+('; source unavailable' if not e['available'] else '')+('; side '+e['side'] if e.get('side') else '')+('; community '+str(e['community']) if e.get('community') else ''))+'\n'
    if t=='membership':return '- '+safe(e['kind']+' '+e['tag'])+'\n'
    if t=='change_candidate':return '- '+safe(f"Investigate {p(e['path'])}; "+', '.join(f'{k} at hop {v}' for k,v in e['roles'].items()))+'\n'
    if t=='candidate':return '- '+safe(f"Candidate {p(e['path'])}; {e['reason']}; {e['source_lines']} lines")+'\n'
    if t=='origin':return '- '+safe(f"Origin {e['method']} {e['origin']}; seeds: "+(', '.join(p(x) for x in e['seeds']) or 'none'))+'\n'
    if t=='composition':return '- '+safe(f"{e['side']} composition ({e['files']} files, non-exclusive): "+', '.join(f'{k} {v}' for k,v in e['packages'].items())+f"; unknown {e['unknown']}")+'\n'
    if t=='module_composition':return '- '+safe(f"{e['side']} modules: "+', '.join(f'{k} {v}' for k,v in e['modules'].items()))+'\n'
    if t=='source_unavailable':return '- '+safe(f"Supporting source unavailable: {p(e['path'])}")+'\n'
    return '- '+compact(e)+'\n'


def markdown_header(meta, heading):
    if 'snapshot' not in meta: return heading+'\n'+''.join(f'{k}: {compact(v)}\n' for k,v in meta.items())+'\n'
    m=meta; scope=m['scope']; primary=m.get('primary',[])
    title=m.get('label') or (m.get('symbol') or {}).get('name') or scope
    lines=[heading+' — '+safe(title),f"{scope} | {m['detail']} | {m['primary_count']} primary | {m['status']} | {m['max_bytes']} B max"]
    if len(primary)==1:lines.append('@ = '+safe(primary[0]))
    if m.get('symbol'):
        e=m['symbol'];lines.append(safe(f"{e['kind']} @{e['id']} — {shorten(e['definition'],{},primary[0] if len(primary)==1 else None)}; ctx {e['context']}"))
    lines.append('Snapshot '+m['snapshot'])
    if 'analysis' in m:lines.append(f"Analysis {m['analysis']} (level {m['partition_level']})")
    if 'audit' in m:lines.append('Audit '+m['audit'])
    if 'scope_id' in m:lines.append('Scope '+m['scope_id'])
    if 'candidate_count' in m:lines.append(f"Surrounding candidates: {m['candidate_count']} (selection candidates, not necessarily dependencies)")
    for k in ('discovery','evidence'):
        v=m[k]; text=v['lens']+ (f"; kinds {','.join(v['kinds'])}" if v['kinds'] is not None else '')
        if k=='evidence' and v['contexts']==m['discovery']['contexts']:text+='; same contexts'
        else:text+='; contexts '+(','.join(v['contexts']) if v['contexts'] is not None else 'all captured')
        lines.append(k.capitalize()+': '+text)
    lines.append('Workspace pairs: '+', '.join(f'{k} {v}' for k,v in m['workspace_pairs'].items()))
    lines.append('Records: '+', '.join(f'{k} {v}' for k,v in m['categories'].items() if v)+'; '+str(m['outside_discovery_selection_records'])+' outside discovery selection; '+str(m['outside_discovery_graph_records'])+' outside discovery graph')
    lines.append('Static evidence does not establish completeness. Omitted contexts: '+str(m['omitted_units'])+'. See capture limitations.')
    cov=m['coverage']
    if cov:lines.append('Coverage observations: '+', '.join(f'{k} {v}' for k,v in cov.items() if k!='records'))
    if m.get('change_scope'):
        c=m['change_scope'];lines.append(f"Change scenario: {c['scenario']}; {c['candidates']} external candidates (observed reach, not required changes)")
    if m.get('discovery_measurements'):
        lines.append('Discovery: '+', '.join(f'{k} {v:.3g}' if isinstance(v,float) else f'{k} {v}' for k,v in m['discovery_measurements'].items()))
    if m.get('seam_sides'):lines.append('Sides: '+ '; '.join(f'{letter} = {x["label"]}' for letter,x in zip('AB',m['seam_sides'])))
    if m.get('aliases'):lines.append('Paths: '+', '.join(f'{a} = {p}' for p,a in m['aliases'].items()))
    if m.get('related_file'):lines.append('Related: '+safe(m['related_file']))
    if m.get('evidence_ids'):lines.append('Evidence IDs: '+','.join(m['evidence_ids']))
    lines.append('Evidence: '+m['evidence_scope']+'; source: '+m['source_policy']+'. Pairs: discovery+extra; # = example ID; ?owner = unknown.'+(' Non-workspace detail deferred by policy: '+str(m['policy_deferred_records'])+'.' if m['policy_deferred_records'] else ''))
    lines.append('More: --detail evidence/complete (complete requires --output FILE); --evidence-scope all/internal/external/runtime/other; --related-file; --evidence-kind; --evidence-id; contexts.')
    return '\n'.join(lines)+'\n\n'


def render(meta, entries, total, *, format='markdown', budget=4096, heading='# Gordian context', markdown_entry=None):
    """Atomic entries; actual serialized bytes, including final omission accounting."""
    require(budget is None or type(budget) is int and budget>0,'Byte budget must be positive')
    head=('{"metadata":'+compact(meta)+',"entries":[' if format=='json' else markdown_header(meta,heading))
    size=len(head.encode()); parts=[]; accepted=[]; seen=Counter(); omitted=Counter(); source_lines=0; detailed=0; aggregated=0; overlap=0; pair_summary=Counter(); pair_detail=Counter()
    def tail():
        represented=detailed+aggregated-overlap
        summary=dict(matched_records=total,presented_records=represented,omitted_records=total-represented,
                     omitted_entries=sum(omitted.values()),omitted_source_entries=omitted['source'],source_lines=source_lines,
                     detailed_records=detailed,aggregated_records=aggregated-overlap,
                     presented_pairs=seen['dependency']-omitted['dependency'],omitted_pairs=omitted['dependency'],
                     presented_members=seen['file']-omitted['file'],omitted_members=omitted['file'],
                     omitted_symbols=omitted['symbol'],omitted_by_type={k:v for k,v in sorted(omitted.items()) if v})
        return '],"summary":'+compact(summary)+'}\n' if format=='json' else '\nSummary: '+compact({k:v for k,v in summary.items() if (v or k in ('matched_records','presented_records','omitted_records','detailed_records','aggregated_records','source_lines','presented_pairs','omitted_pairs','presented_members','omitted_members'))})+'\n'
    def fits():return budget is None or size+len(tail().encode())<=budget
    require(fits(),'Mandatory metadata exceeds byte budget; narrow selection or increase --max-bytes')
    def account(entry,count,length,lines,sign):
        nonlocal size,source_lines,detailed,aggregated,overlap
        t=entry['type'];pair=entry.get('_pair');size+=sign*length;source_lines+=sign*lines
        is_detail=t in ('evidence','canonical')
        if is_detail:detailed+=sign*count
        else:aggregated+=sign*count
        if pair is not None:
            before=min(pair_summary[pair],pair_detail[pair])
            (pair_detail if is_detail else pair_summary)[pair]+=sign*count
            overlap+=min(pair_summary[pair],pair_detail[pair])-before
    def remove(entry,count,length,lines):
        account(entry,count,length,lines,-1);omitted[entry['type']]+=1
    for entry,count,mandatory in entries:
        t=entry['type'];seen[t]+=1
        part=compact({k:v for k,v in entry.items() if k!='_pair'}) if format=='json' else markdown_entry(entry) if markdown_entry else entry_md(entry,meta['primary'][0] if len(meta.get('primary',[]))==1 else None,meta.get('aliases'),meta)
        length=len(part.encode())+(1 if format=='json' and parts else 0)
        lines=entry['lines'][1]-entry['lines'][0]+1 if t=='source' and entry['source'] else 0
        account(entry,count,length,lines,1)
        if not fits():
            require(not mandatory,'Mandatory primary source or metadata exceeds byte budget; narrow selection or increase --max-bytes')
            remove(entry,count,length,lines);continue
        parts.append(part);accepted.append((entry,count,length,lines,mandatory))
    while not fits():
        require(bool(accepted) and not accepted[-1][-1],'Mandatory metadata/summary exceeds byte budget; narrow selection or increase --max-bytes')
        entry,count,length,lines,_=accepted.pop();parts.pop();remove(entry,count,length,lines)
    result=(head+(',' if format=='json' else '').join(parts)+tail()).encode('utf-8')
    require(budget is None or len(result)<=budget,'Serialized context exceeds byte budget')
    return result


def context(ev, scope, discovery, *, evidence_lens='combined', contexts=None, kinds=None,
            detail='briefing', format='markdown', budget=4096, include_source=False,
            supporting=False, analysis=None,audit=None, related=None, evidence_ids=None, evidence_scope=None, change=None):
    s=ev.snapshot; members=scope['members']; entity=scope['entity']
    dp,dc,dk=selection(s,**discovery)
    ep,ec,ek=selection(s,evidence_lens,dp['contexts'] if contexts is None else contexts,kinds)
    rows=retrieve_records(ev,scope,ep,ek,related=related,ids=evidence_ids)
    require(not change or (related is None and evidence_ids is None and evidence_scope is None), 'Change scenarios cannot be combined with related-file, evidence-id or evidence-scope filters')
    scenario_candidates=change_candidates(ev,scope,rows,ep,change) if change else []
    require(evidence_scope is None or evidence_scope in EVIDENCE_SCOPES,'Unknown evidence scope')
    if evidence_scope and evidence_scope!='all':rows=[r for r in rows if category(r,ev.files)==evidence_scope]
    categories=defaultdict(list)
    for r in rows:categories[category(r,ev.files)].append(r)
    explicit=bool(evidence_scope or related is not None or evidence_ids is not None or kinds is not None or evidence_lens!='combined')
    # Exact symbol and explicit filters retain all matching detail; the ordinary
    # architectural view summarises non-workspace records without dropping them.
    detail_rows=rows if entity or explicit else categories['workspace']
    ctx_refs=short_ids(ev.contexts); entity_refs=short_ids(ev.entities)
    pairs=defaultdict(list); counts=Counter(); outside=0; outside_graph=0
    for r in rows:
        counts[direction(r,scope)]+=1; outside+=not matches(r,dp,dk,dc)
        outside_graph+=not (matches(r,dp,dk,dc) and workspace_pair(r,ev.files))
        a,b=r['from_file'],r['to_file']
        if workspace_pair(r,ev.files):
            pairs[a,b].append(r)
    pair_counts=Counter(direction(rs[0],scope) for rs in pairs.values())
    # File dependency direction differs from symbol direction for relationships inside the same file.
    directions=('A→B','B→A') if scope['sides'] else ('incoming','outgoing','internal')
    meta=dict(snapshot=fingerprint(s),scope=scope['kind'],detail=detail,primary_count=len(members),
              discovery=dp,evidence=ep,record_directions={k:counts[k] for k in directions},workspace_pairs={k:pair_counts[k] for k in directions},
              outside_discovery_selection_records=outside,outside_discovery_graph_records=outside_graph,status=s['status'],limitations='Static evidence; absence is not independence or behavioural coverage. Source roles do not establish entity ownership. See snapshot limitations.',
              source_policy='primary + supporting' if supporting else 'primary' if include_source else 'none',
              max_bytes=budget, retrieval='Repeat scope with --detail evidence or --detail complete --output FILE; narrow with --related-file, --evidence-kind or --evidence-id. Complete output is canonical JSON; use contexts for full context IDs.')
    if change:
        meta['change_scope']=dict(scenario=change,candidates=len(scenario_candidates),basis='Observed workspace relationships; potential investigation, not predicted changes.')
    coverage=Counter()
    for i in members:
        for c,counts_by_context in ev.coverage.get(i,{}).items():
            if c in ec:coverage.update(counts_by_context)
    meta['coverage']=dict(sorted(coverage.items()))
    meta['categories']={k:len(categories[k]) for k in EVIDENCE_SCOPES if k!='all'}
    meta['evidence_scope']=evidence_scope or ('all' if entity or detail=='complete' or explicit else 'workspace-first')
    meta['policy_deferred_records']=len(rows)-len(detail_rows) if detail!='complete' else 0
    if detail=='briefing' and not entity:meta['briefing_note']='Pair and category aggregates are summaries, not occurrence-level detail.'
    meta['selected_context_counts']={'discovery':len(dc),'evidence':len(ec)}
    meta['omitted_units']=len(s['omitted_units'])
    if scope['kind'] in ('file','symbol') or detail=='complete': meta['primary']=sorted(ev.path(i) for i in members)
    if format=='markdown':
        meta['aliases']=path_aliases([ev.path(i) for r in detail_rows for i in (r['from_file'],r['to_file']) if i is not None]+[ev.path(i) for i in sorted(members)], [ev.path(i) for i in ev.files])
    if scope['id'] and not entity:meta['scope_id']=scope['id']
    if scope['architectural'] is not None:meta['discovery_measurements']=scope['architectural']
    if scope['side_labels'] is not None:meta['seam_sides']=scope['side_labels']
    if scope['label']:meta['label']=scope['label'];meta['scope_tag']=scope['tag']
    if scope.get('origins'):
        meta['candidate_count']=len({i for o in scope['origins'] for i in o['omitted_candidates']})
        if detail=='complete':meta['island_origins']=scope['origins']
    if analysis:meta.update(analysis=digest(analysis),partition_level=scope['level'])
    if audit:meta['audit']=digest(audit)
    if entity:meta['symbol']=dict(id=entity['id'],name=ev.qualified(entity),kind=entity['kind'],definition=ev.where(entity['source']),context=ctx_refs.get(entity['context'],'unscoped'))
    if related is not None:meta['related_file']=ev.path(related)
    if evidence_ids is not None:meta['evidence_ids']=sorted(evidence_ids)
    memberships={i:c['tag'] for c in scope['partition']['communities'] for i in c['members']} if scope['partition'] else {}
    seam_memberships=defaultdict(list); island_memberships=defaultdict(list)
    if audit:
        for r in audit['seams']:
            for i in r['members']: seam_memberships[i].append(r['tag'])
        for r in audit['islands']:
            for i in r['members']: island_memberships[i].append(r['tag'])
    def file_entries():
        for i in sorted(members,key=ev.path):
            f=ev.files[i]; active=set(f['active_contexts']); selected=dc
            incident=any(workspace_pair(r,ev.files) and matches(r,dp,dk,dc) for r in ev.by_file.get(i,()))
            status=file_status(active&selected,incident)
            item=dict(type='file',path=ev.path(i),role=classify(f,ev.contexts),projection_status=status,available=i in ev.paths)
            if scope['partition']:
                item['community']=memberships.get(i)
            if audit:
                item['seams']=sorted(seam_memberships[i]);item['islands']=sorted(island_memberships[i])
            if scope['sides']:item['side']='A' if i in scope['sides'][0] else 'B'
            yield item,0,False
    def entries():
        sources=source_entries(ev,scope,rows,supporting) if include_source else iter(())
        first_support=None
        for entry,mandatory in sources:
            if not mandatory:
                first_support=entry;break
            yield entry,0,True
        if detail=='complete':
            yield from file_entries()
            for item in scenario_candidates:yield item,0,False
            for r in rows:yield dict(type='canonical',record=r),1,True
            return
        # Scope membership and origins precede occurrence detail.
        for origin in scope.get('origins',[]):
            ident=origin['origin']; label=ev.path(ident) if origin['method']=='file' else next((x['label'] for x in (audit['seams'] if origin['method']=='seam' else scope['partition']['communities']) if x['id']==ident),ident)
            yield dict(type='origin',method=origin['method'],origin=label,seeds=sorted(ev.path(i) for i in origin['seeds'])),0,False
        yield from file_entries()
        for item in scenario_candidates:yield item,0,False
        if first_support is not None:
            yield first_support,0,False
            for entry,mandatory in sources:yield entry,0,mandatory
        module_composition=[]
        if scope['kind'] in ('community','seam','island'):
            modules=module_paths(s,dict(parameters=dp,nodes={i:None for i,f in ev.files.items() if f['workspace']}),ev)
            for side,group in zip(('A','B') if scope['sides'] else ('Primary',),scope['sides'] or (members,)):
                comp=composition(group,modules)
                module_composition.append(dict(type='module_composition',side=side,modules=comp.pop('modules')))
                yield dict(type='composition',side=side,files=len(group),**comp),0,False
        selected_entities=[] if entity else [e for i in members for e in ev.entities_by_file.get(i,()) if ep['contexts'] is None or e['context'] in ec]
        used=Counter(x for r in rows for x in (r['owner'],r['target']) if x)
        def symbols():
            for e in sorted(selected_entities,key=lambda e:(-used[e['id']],e['id'])):
                yield dict(type='symbol',ref=entity_refs[e['id']],name=ev.qualified(e),kind=e['kind'],definition=ev.where(e['source']),context=ctx_refs.get(e['context'],'unscoped')),0,False
        # Pair inventory precedes occurrence detail; the renderer counts their overlap once.
        groups={(direction(rs[0],scope),a,b):rs for (a,b),rs in pairs.items()}
        if entity and entity['context']:
            c=entity['context'];yield dict(type='context',ref=ctx_refs[c],label=context_label(ev.contexts[c]),test_build=ev.contexts[c].get('test',False)),0,False
        if not entity:
            for (d,a,b),rs in ordered_pairs(groups,scope,dp,dk,dc,ev.files):
                yield dict(type='dependency',_pair=(a,b),direction=d,origin=ev.path(a),target=ev.path(b),kinds=dict(sorted(Counter(r['kind'] for r in rs).items())),records=len(rs),resolutions=dict(sorted(Counter(r['resolution'] for r in rs).items())),outside_discovery=sum(not matches(r,dp,dk,dc) for r in rs),first_location=ev.where(rs[0]['site']),occurrences_deferred=True),len(rs),False
        def inventory(k):
            rs=categories[k]; item=dict(type='inventory',category=k,records=len(rs))
            if k=='external':
                packages=Counter()
                for r in rs:
                    names={ev.files[i]['path'].split('/')[1] if ev.files[i]['path'].startswith('dependency/') else 'unidentified external' for i in (r['from_file'],r['to_file']) if not ev.files[i]['workspace']}
                    packages.update(names)
                item['packages']=dict(sorted(packages.items()))
            return item,len(rs),False
        if detail=='briefing' and not entity and not (explicit and evidence_scope not in (None,'workspace')):
            if scope['kind'] in ('file','files'):yield from symbols()
            for k in EVIDENCE_SCOPES:
                if k!='all' and k!='workspace' and categories[k]:
                    yield inventory(k)
        else:
            for item,n in grouped(ev,detail_rows,scope,dp,dk,entity_refs,ctx_refs,short_ids(ev.relations)):
                yield item,n,False
            if not entity and not explicit:
                for k in EVIDENCE_SCOPES:
                    if k!='all' and k!='workspace' and categories[k]:
                        yield inventory(k)
        for item in module_composition:yield item,0,False
        if scope.get('origins'):
            candidates={}
            for origin in scope['origins']:
                for r in origin['omitted_details']:candidates[(r['file'],r['reason'])]=r
            for (i,_),r in sorted(candidates.items(),key=lambda x:(ev.path(x[0][0]),x[0][1])):
                yield dict(type='candidate',path=ev.path(i),reason=r['reason'],source_lines=r['source_lines']),0,False
        if scope['kind'] in ('file','symbol') and audit:
            i=next(iter(members))
            for kind,tags in (('Seam',seam_memberships[i]),('Island',island_memberships[i])):
                for tag in sorted(tags):yield dict(type='membership',kind=kind,tag=tag),0,False
        if detail!='briefing' or scope['kind'] not in ('file','files') or (explicit and evidence_scope not in (None,'workspace')):yield from symbols()
        for c in sorted(({r['context'] for r in detail_rows}|{ev.entities[r['target']]['context'] for r in detail_rows if r['target']}|({entity['context']} if entity else set()))-{None}):
            if not entity or c!=entity['context']:
                yield dict(type='context',ref=ctx_refs[c],label=context_label(ev.contexts[c]),test_build=ev.contexts[c].get('test',False)),0,False

    return render(meta,entries(),len(rows),format=format,budget=budget)
