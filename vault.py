"""Obsidian presentation of a projection and, optionally, one partition level."""
from collections import defaultdict
from posixpath import relpath, dirname
from urllib.parse import quote
import hashlib
import json
import re
import colorsys
from snapshot import write_json, digest, canonical
from graph import selected_contexts, context_label, project, selection
from context import grouped, render, short_ids
from evidence import Evidence, edge_indexes
from roles import classify
from naming import composition, module_paths
from common import require


def note_path(logical):
    # Encode unsafe Obsidian/Windows path characters. Preserve the hierarchy.
    encoded=[]
    for p in logical.split('/'):
        value=quote(p,safe='-_.')
        if value in ('.','..') or value.upper().split('.')[0] in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
            value='_'+value
        if len(value)>100: value=value[:70]+'-'+digest(p)[:16]
        encoded.append(value)
    return 'files/'+'/'.join(encoded)+'.md'


def note_paths(snapshot, graph):
    files={f['id']:f for f in snapshot['files']}
    notes={i:note_path(files[i]['path']) for i in sorted(graph['nodes'])}
    groups=defaultdict(list)
    for i,p in notes.items(): groups[p.casefold()].append(i)
    for group in groups.values():
        if len(group)>1:
            for i in group: notes[i]=notes[i][:-3]+'-'+i[:16]+'.md'
    require(len(set(p.casefold() for p in notes.values()))==len(notes),'Obsidian note collision')
    return notes


def md(text):
    return str(text).replace('\\','\\\\').replace('|','\\|').replace('[','\\[').replace(']','\\]').replace('\n',' ')


def link(path, label):
    # Obsidian uses actual encoded filenames. Escape unsafe alias characters by
    # omitting them, not by changing the target path.
    alias=str(label).replace('|','¦').replace('[','(').replace(']',')').replace('\n',' ')
    return f'[[{path.removesuffix(".md")}|{alias}]]'


def properties(**values):
    # JSON scalars/arrays are valid YAML, including arbitrary Unicode and quoting.
    return ['---', *(f'{k}: {json.dumps(v, ensure_ascii=False)}' for k,v in values.items()), '---', '']


def colour(ident):
    # Deterministic membership-derived hue. Colours are aids, not unique IDs.
    hue=int(ident[2:10],16)/2**32
    rgb=colorsys.hsv_to_rgb(hue,.62,.88)
    return sum(round(x*255) << shift for x,shift in zip(rgb,(16,8,0)))


def coverage_report(snapshot):
    result={k:snapshot[k] for k in ('status','selection','producers','coverage','diagnostics',
                                    'limitations','omitted_units','file_coverage','diagnostic_sites')}
    for k in ('omitted_units','file_coverage','diagnostic_sites'): result[k]=sorted(result[k],key=canonical)
    return result


def write_vault(directory,snapshot,graph,paths,analysis=None,level=None,audit=None,comparison=None):
    directory.mkdir()
    ev=Evidence(snapshot,paths)
    files=ev.files
    notes=note_paths(snapshot,graph)
    chosen=selected_contexts(snapshot,graph)
    contexts=ev.contexts
    _,incoming,outgoing=edge_indexes(graph)
    relations=ev.relations
    combined=project(snapshot,contexts=graph['parameters']['contexts'],evidence=ev) if graph['parameters']['lens']!='combined' or graph['parameters']['kinds'] is not None else graph
    _,combined_in,combined_out=edge_indexes(combined)
    membership={}; partition=None
    if analysis is not None:
        require(graph['parameters']==analysis['projection'], 'Vault projection differs from analysis')
        level=len(analysis['levels'])-1 if level is None else level
        require(type(level) is int and 0<=level<len(analysis['levels']), 'Invalid partition level')
        partition=analysis['levels'][level]
        membership={i:c for c in partition['communities'] for i in c['members']}
    seam_by_file=defaultdict(list); island_by_file=defaultdict(list)
    if audit is not None:
        require(partition is not None and audit['level']==level and audit['discovery_projection']==graph['parameters'] and audit['analysis_id']==digest(analysis), 'Vault audit differs from analysis')
        for seam in audit['seams']:
            for i in seam['members']: seam_by_file[i].append(seam)
        for island in audit['islands']:
            for i in island['members']: island_by_file[i].append(island)
    historical_tags=defaultdict(set); historical_rows=defaultdict(list)
    if comparison:
        from snapshot import fingerprint
        require(comparison['after_snapshot']==fingerprint(snapshot) and comparison['compared_projection'][1]==graph['parameters'], 'Comparison differs from vault snapshot or projection')
        require(comparison['scope']['kind']=='workspace','Historical vault requires whole workspace')
        require(comparison['comparison_id']==digest({k:v for k,v in comparison.items() if k!='comparison_id'}),'Comparison digest mismatch')
        for r in comparison['inventory']:
            if r['after'] and r['status']!='unchanged':historical_tags[r['after']['id']].add('source-'+r['status'])
        fm=comparison['file_correspondence']
        for r in comparison['dependencies']:
            if r['status']=='retained':continue
            ids=set(r['after']['files']) if r['after'] else {fm[i] for i in r['before']['files'] if i in fm}
            for i in ids:
                historical_tags[i].add('dependency-'+r['status']);historical_rows[i].append(r)
        write_json(directory/'comparison.json',comparison)
        overview=['# Historical comparison','','Static observations in corresponding contexts only; not proof of runtime change.', '', 'Baseline: '+comparison['before_snapshot'],'Candidate: '+comparison['after_snapshot'],'','Comparability: '+comparison['compatibility']['status'],*comparison['compatibility']['limitations'],'','## Measurements','', '```json',json.dumps(comparison['measurements'],ensure_ascii=False,indent=2),'```','','## Removed or unmatched baseline files','']
        overview += ['- '+md(r['before']['path'])+' ('+r['status']+')' for r in comparison['inventory'] if r['before'] and not r['after']]
        overview += ['', 'Complete correspondence, transitions and evidence references: comparison.json.']
        (directory/'History.md').write_text('\n'.join(overview)+'\n',encoding='utf-8')
    entity_refs=short_ids(ev.entities); ctx_refs=short_ids(contexts); relation_refs=short_ids(relations)
    params,_,allowed=selection(snapshot,**graph['parameters'])
    def dependency(e,other,graph_link):
        label=link(notes[other],files[other]['path']) if graph_link else md(files[other]['path'])
        return [f'- {label} — {", ".join(e["kinds"])} ({len(e["evidence"])} evidence records; {len(e["contexts"])} contexts)']
    lens=params['lens'] if params['kinds'] is None else 'custom: '+', '.join(params['kinds'])
    for i in sorted(notes,key=lambda i:files[i]['path']):
        f=files[i]; p=directory/notes[i]; p.parent.mkdir(parents=True,exist_ok=True)
        data=ev.source(i,cache=False) if f['available'] else b''
        if f['sha256'] is not None: require(hashlib.sha256(data).hexdigest()==f['sha256'],f'Captured source changed: {f["path"]}')
        text=data.decode(f['encoding'],errors='replace')
        node=graph['nodes'][i]; community=membership.get(i)
        role=classify(f,contexts)
        tags=['gordian/status/'+node['status'],*['gordian/role/'+r for r in role]]
        if node['active_contexts']: tags.append('gordian/membership/active')
        if not community: tags.append('gordian/assignment/unassigned')
        if len(role)>1: tags.append('gordian/role/mixed')
        if community: tags.append('gordian/community/'+community['tag'])
        tags += ['gordian/seam/'+s['tag'] for s in seam_by_file[i]]
        tags += ['gordian/island/'+s['tag'] for s in island_by_file[i]]
        tags += ['gordian/change/'+t for t in sorted(historical_tags[i])]
        lines=properties(gordian_status=node['status'],gordian_isolated=node['isolated'],gordian_lens=lens,
                         community_id=community['id'] if community else None,
                         community_label=community['label'] if community else None, community_tag=community['tag'] if community else None,
                         gordian_active_contexts=[ctx_refs[c] for c in node['active_contexts']],
                         gordian_role_basis=[r+': '+', '.join(b) for r,b in role.items()],
                         gordian_selected_contexts=[ctx_refs[c] for c in chosen],tags=tags)
        lines += [f'# {md(f["path"])}','',f'**Projection status:** {node["status"]}; lens: {lens}',
                  f'**Source role:** {md("; ".join(r+" ("+", ".join(b)+")" for r,b in role.items()))} (source role is not entity ownership)',
                  f'**Community:** {link("communities/"+community["tag"],community["label"]) if community else "not assigned"}',
                  f'**Source SHA-256:** `{f["sha256"] or "unavailable"}`','', '## Depends on','']
        edges=sorted(outgoing[i],key=lambda e:files[e['target']]['path'])
        for e in edges: lines.extend(dependency(e,e['target'],True))
        if not edges: lines.append('No verified outgoing workspace dependencies in this projection. This is not proof of independence.')
        lines+=['','## Depended on by','']
        for e in sorted(incoming[i],key=lambda e:files[e['source']]['path']): lines.extend(dependency(e,e['source'],False))
        if not incoming[i]: lines.append('No verified incoming workspace dependencies in this projection.')
        projected={k for e in outgoing[i]+incoming[i] for k in e['evidence']}
        if projected:
            scope=dict(members={i},entity=None,sides=None)
            rows=[relations[k] for k in sorted(projected)]
            entries=((entry,n,False) for entry,n in grouped(ev,rows,scope,params,allowed,entity_refs,ctx_refs,relation_refs))
            lines+=['',render(dict(retrieval='Use gordian context --file PATH --detail evidence for more; context references are listed in Overview.'),entries,len(rows),budget=4096,heading='## Selected projection evidence').decode().rstrip()]
        extra=[e for e in combined_out[i]+combined_in[i] if set(e['evidence'])-projected]
        if extra:
            lines+=['','## Additional Combined evidence (same contexts; non-graph references)','']
            for e in extra:
                rs=[relations[k] for k in e['evidence'] if k not in projected]
                lines.append(f'- {md(ev.path(e["source"]))} → {md(ev.path(e["target"]))}: {len(rs)} records ({", ".join(sorted({r["kind"] for r in rs}))})')
        if seam_by_file[i]: lines+=['','## Seams','']+['- '+link('seams/'+s['tag'],s['label']) for s in seam_by_file[i]]
        if island_by_file[i]: lines+=['','## Primary audit scopes','']+['- '+link('islands/'+s['tag'],s['label']) for s in island_by_file[i]]
        lines+=['',f'Evidence references are unique prefixes of canonical relationship IDs; complete IDs and pairs: [dependency index]({relpath("dependencies.json",dirname(notes[i]))}). Occurrence records and source bytes are in the originating snapshot bundle.']
        longest=max((len(x) for x in re.findall(r'`+',text)),default=0)
        fence='`'*max(3,longest+1)
        if historical_rows[i]:
            lines+=['','## Historical dependency observations (plain text)','']
            for r in historical_rows[i]:
                v=r['after'] or r['before']
                lines.append('- '+md(' → '.join(v['paths']))+': '+r['status'])
        lines+=['','## Source','',fence+re.sub(r'[^a-zA-Z0-9_+-]','',f['language']),text,fence,'']
        p.write_text('\n'.join(lines),encoding='utf-8')
    # Navigation notes are outside files/. Never create artificial source-to-source links.
    lines=['# Gordian architecture map','','Static semantic dependencies.','',
           f'- Lens: {md(lens)}', f'- Source notes: {len(notes)}',f'- Directed workspace edges: {len(graph["edges"])}',
           f'- Selected evidence records: {sum(len(e["evidence"]) for e in graph["edges"])}',f'- Analysis status: {snapshot["status"]}',
           '', '## Use the graph','', 'The global graph is configured with `path:files/` to exclude navigation pages. Only outgoing semantic dependencies form source-to-source links; incoming and cross-lens references are plain text. Enable arrows to inspect direction. Navigation links are outside the files filter. Backlinks may also include community navigation pages. Obsidian graph layout does not establish direction or runtime reachability. Context-specific edges may coexist without being simultaneously active.',
           '', '## Source-role graph filters','',
           '- Implementation: `path:files/ tag:#gordian/role/implementation`',
           '- Tests: `path:files/ (tag:#gordian/role/integration-test OR tag:#gordian/role/test-support)`',
           '- Active membership: `path:files/ tag:#gordian/membership/active`',
           '- Inactive: `path:files/ tag:#gordian/status/inactive`',
           '- Isolated active: `path:files/ tag:#gordian/status/isolated`',
           '- Community members: `path:files/ tag:#gordian/community/TAG`',
           '- Seam participants: `path:files/ tag:#gordian/seam/TAG`',
           '- Audit-island primary members: `path:files/ tag:#gordian/island/TAG`',
           'Colour groups do not spatially cluster files. Test roles are not behavioural coverage.',
           '', '## Originating observation contexts','']
    lines += [f'- {md(context_label(contexts[c]))} — `{ctx_refs[c]}` = `{c}`' for c in chosen]
    if not chosen: lines.append('- No selected observation contexts.')
    lines+=['','## File status','', 'Active = observed membership with a projected edge; isolated = observed membership without a projected edge; referenced = endpoint without selected membership (including origin-only evidence); inactive = neither selected membership nor an incident projected edge. All files remain visible in the vault. Inactive files are excluded from clustering.']
    for status in ('active','referenced','isolated','inactive'):
        ids=[i for i,n in graph['nodes'].items() if n['status']==status]
        lines.append(f'- {status}: {len(ids)}')
        if status!='active':
            lines.extend('  - '+link(notes[i],files[i]['path']) for i in sorted(ids,key=lambda i:files[i]['path']))
    if partition is not None:
        lines+=['','## Communities','',f'Partition level {level} (zero-based), resolution {analysis["resolution"]}, seed {analysis["seed"]}.',
                f'Algorithm: {analysis["algorithm"]} {analysis["dependency_version"]}; affinity {analysis["weighting"]}; hierarchy {analysis["hierarchy"]}.',
                f'Snapshot fingerprint: `{analysis["snapshot_fingerprint"]}`',
                '[[communities/Index|Community index]]', 'Architectural graph filter: `path:communities/ -path:communities/Index.md`.']
    if audit is not None:
        lines+=['','## Audit','', '[[seams/Index|Seam index]]', '[[islands/Index|Audit-island index]]', 'Complete analytical artifact: audit.json.']
    lines+=['','## Coverage and limitations','']+['- '+x for x in snapshot['limitations']]
    if snapshot['omitted_units']: lines += ['','Some observation contexts were omitted; see coverage.json in this vault.']
    (directory/'Overview.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    colors=[dict(query='tag:#gordian/assignment/unassigned (tag:#gordian/role/integration-test OR tag:#gordian/role/test-support)',color=dict(a=1,rgb=0xD39B42)),dict(query='tag:#gordian/status/inactive',color=dict(a=1,rgb=0x808080)),
            dict(query='tag:#gordian/status/isolated',color=dict(a=1,rgb=0xB0B0B0))]
    if partition is not None:
        write_communities(directory,partition,files,notes,lens,level,module_paths(snapshot,graph,ev))
        colors.extend(dict(query='tag:#gordian/community/'+c['tag'],color=dict(a=1,rgb=colour(c['id'])))
                      for c in partition['communities'] if c['statuses']!={'isolated':1})
    if audit is not None:
        write_audit(directory,audit,partition,files,notes,contexts)
        write_json(directory/'audit.json',audit)
    (directory/'.obsidian').mkdir()
    write_json(directory/'.obsidian/graph.json',dict(search='path:files/',showTags=False,showAttachments=False,
                                                     hideUnresolved=True,showOrphans=True,colorGroups=colors))
    dependencies = dict(graph, notes=notes)
    if comparison:
        dependencies['snapshot_fingerprint'] = comparison['after_snapshot']
    write_json(directory/'dependencies.json', dependencies)
    write_json(directory/'coverage.json',coverage_report(snapshot))
    return notes


def write_communities(directory,partition,files,notes,lens,level,modules):
    root=directory/'communities';root.mkdir()
    communities={c['id']:c for c in partition['communities']}
    def clink(i): return link('communities/'+communities[i]['tag'],communities[i]['label'])
    outgoing,incoming=defaultdict(list),defaultdict(list)
    for q in partition['quotient']:
        outgoing[q['source']].append(q);incoming[q['target']].append(q)
    index=['# Communities','',f'Lens: {md(lens)}; partition level: {level}.','',
           'Metrics describe projected dependencies, not quality. Counts are directed file pairs unless stated otherwise.','']
    for c in sorted(communities.values(),key=lambda c:(-len(c['members']),c['label'],c['id'])):
        i=c['id'];index.append(f'- {clink(i)} — {len(c["members"])} files, {c["source_lines"]} source lines, {c["incoming_directed"]} incoming / {c["outgoing_directed"]} outgoing')
        def metric(v): return 'undefined' if v is None else f'{v:.4f}'
        lines=properties(community_id=i,community_label=c['label'],community_tag=c['tag'],tags=['gordian/architecture'])+[f'# {md(c["label"])}','',f'Label basis: {c["label_basis"]}','', '[[communities/Index|All communities]]','',
               f'- Files: {len(c["members"])}; statuses: {md(c["statuses"])}',
               f'- Semantic composition (non-exclusive file counts): {md(composition(c["members"],modules))}',
               f'- Source lines: {c["source_lines"]} ({c["unavailable_source_files"]} unavailable files excluded)',
               f'- Internal / incoming / outgoing directed edges: {c["internal_directed"]} / {c["incoming_directed"]} / {c["outgoing_directed"]}',
               f'- Distinct external files: {c["distinct_external_files"]}',
               f'- Binary undirected internal / cut edges: {c["undirected_internal"]} / {c["undirected_cut"]}',
               f'- Cohesion (directed density): {metric(c["cohesion"])}',f'- Conductance (binary cut / smaller volume): {metric(c["conductance"])}',
               f'- Affinity retention (inferred, not observed coupling): {metric(c["affinity_retention"])}',
               f'- Relationship composition (evidence records): {md(c["relationship_composition"])}',
               f'- Coverage (selected reference observations): {md(c["coverage"])}',
               f'- Active contexts: {len(c["active_contexts"])}; outgoing origin contexts: {len(c["origin_contexts"])}; incoming origin contexts: {len(c["incoming_origin_contexts"])}',
               '', '## Architectural locality','',*locality_notes(c),'', '## Members','']
        lines += ['- '+link(notes[f],files[f]['path']) for f in sorted(c['members'],key=lambda f:files[f]['path'])]
        for heading,edges,other in [('Outgoing communities',outgoing[i],'target'),('Incoming communities',incoming[i],'source')]:
            lines+=['','## '+heading,'']
            for q in edges:
                lines.append(f'- {clink(q[other]) if other=="target" else md(communities[q[other]]["label"])} — {q["directed_count"]} directed edges, {q["evidence_count"]} evidence records; {", ".join(q["kinds"])}')
                for a,b in q['file_edges']:
                    lines.append(f'  - {link(notes[a],files[a]["path"])} → {link(notes[b],files[b]["path"])}')
            if not edges: lines.append('None in this projection.')
        (root/(c['tag']+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (root/'Index.md').write_text('\n'.join(index)+'\n',encoding='utf-8')


def write_audit(directory,audit,partition,files,notes,contexts):
    """Human-readable views of the verified audit artifact; no new graph edges."""
    communities={c['id']:c for c in partition['communities']}
    def filelink(i): return link(notes[i],files[i]['path'])
    def clink(i): return link('communities/'+communities[i]['tag'],communities[i]['label'])
    def list_files(ids): return ['- '+filelink(i) for i in ids] or ['None observed.']
    def edges(pairs): return ['- '+filelink(a)+' → '+filelink(b) for a,b in pairs] or ['None observed.']
    def metric(value): return 'undefined' if value is None else f'{value:.4f}'
    def common(kind,r):
        return properties(scope_id=r['id'],scope_label=r['label'],tags=['gordian/navigation/'+kind])+[
            '# '+md(r['label']),'',f'Graph filter: `path:files/ tag:#gordian/{kind}/{r["tag"]}`',
            'Discovery projection: '+md(audit['discovery_projection']),
            'Secondary measurement projection: '+md(audit['measurement_projection']),
            f'Partition level: {audit["level"]}; snapshot status: {audit["snapshot_status"]}.', '', '### Selected observation contexts','',
            *['- '+md(context_label(contexts[c])) for c in audit['compilation_contexts']],
            '', 'Static observations only; no architectural verdict. Complete pair/evidence IDs: [audit artifact](../audit.json); canonical occurrence records: originating snapshot.json.','', *['- '+md(x) for x in audit['limitations']], '']
    associated=defaultdict(list)
    by_pair=defaultdict(list)
    for s in audit['seams']:
        for p in s['file_edges']: by_pair[tuple(p)].append(s['id'])
    for island in audit['islands']:
        ids={o['origin'] for o in island['origins'] if o['method']=='seam'}
        discovery=island['discovery'] or island['measurement']
        ids.update(i for p in discovery['dependencies']['internal']['file_edges'] for i in by_pair[tuple(p)])
        for i in sorted(ids): associated[i].append(island)
    seam_root=directory/'seams'; seam_root.mkdir(); island_root=directory/'islands'; island_root.mkdir()
    index=['# Seams','','One observed boundary per connected unordered community pair. Directional counts are distinct directed file pairs.','']
    for s in audit['seams']:
        a,b=s['communities']; index.append(f'- {link("seams/"+s["tag"],s["label"])} — {s["a_to_b"]["directed_count"]} / {s["b_to_a"]["directed_count"]} directed dependencies; {len(s["side_a"])} / {len(s["side_b"])} files; {s["source_lines"]} lines; {len(s["reciprocal_file_pairs"])} reciprocal pairs')
        lines=common('seam',s)+['[[seams/Index|All seams]]','',f'A: {clink(a)}; B: {clink(b)}','',
            f'- A → B: {s["a_to_b"]["directed_count"]}; B → A: {s["b_to_a"]["directed_count"]}',
            f'- Unordered file pairs: {s["unordered_file_pairs"]}; reciprocal: {len(s["reciprocal_file_pairs"])}',
            f'- Distinct participating lines: {s["source_lines"]}; unavailable files: {len(s["unavailable_members"])}',
            f'- Maximum endpoint concentration: {metric(s["boundary_concentration"])}; sides: {md(s["side_concentration"])}; imbalance: {metric(s["directional_imbalance"])}',
            f'- Relationship evidence composition: {md(s["relationship_composition"])}',f'- Coverage: {md(s["coverage"])}',
            '', '## A files','',*list_files(s['side_a']),'','## B files','',*list_files(s['side_b']),
            '', '## A → B','',*edges(s['a_to_b']['file_edges']),'','## B → A','',*edges(s['b_to_a']['file_edges']),
            '', '## Verified cyclic boundary dependencies','',*edges(s['cyclic_file_edges']),
            '', '## Reciprocal file pairs','',*edges(s['reciprocal_file_pairs']),
            '', '## Associated audit islands (seeded here or containing a seam dependency)','',*['- '+link('islands/'+i['tag'],i['label']) for i in associated[s['id']]]]
        if s['measurement'] is not None:
            m=s['measurement']; lines+=['','## Same boundary in the measurement projection','',f'A → B: {m["a_to_b"]["directed_count"]}; B → A: {m["b_to_a"]["directed_count"]}; {len(m["members"])} files; {m["source_lines"]} lines.', *edges(m['file_edges'])]
        (seam_root/(s['tag']+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    topo=audit['topology']; index+=['','## Directed cycle observations','',f'{len(topo["quotient_cycle_components"])} cyclic quotient components (not proof of file cycles).', f'{sum(c["cross_community"] for c in topo["strong_components"])} verified file SCCs spanning communities.','']
    for c in topo['strong_components']:
        if c['cross_community']: index+=['- '+str(len(c['members']))+' files in '+str(len(c['communities']))+' communities:',*['  - '+filelink(i) for i in c['members']]]
    index+=['','## Other topology observations','',f'{len(topo["articulation_points"])} undirected articulation points; {len(topo["bridge_edges"])} undirected bridges; {len(topo["isolated_active_files"])} active isolated files. Details in audit.json.']
    (seam_root/'Index.md').write_text('\n'.join(index)+'\n',encoding='utf-8')
    index=['# Audit islands','','Primary scope is budgeted; surrounding boundary files are not primary.','']
    seams_by_id={s['id']:s for s in audit['seams']}
    for r in audit['islands']:
        m=r['measurement']; index.append(f'- {link("islands/"+r["tag"],r["label"])} — {len(r["members"])} files; {m["source_lines"]} lines ({r["budget_status"]}); {m["distinct_external_files"]} external files / {m["external_source_lines"]} external lines')
        lines=common('island',r)+['[[islands/Index|All audit islands]]','',
            f'- Captured primary lines: {m["source_lines"]} / {audit["parameters"]["budget"]} ({r["budget_status"]}); unavailable primary files: {m["unavailable_source_files"]}',
            f'- External lines: {m["external_source_lines"]}; unavailable external files: {len(m["unavailable_external_files"])}',
            f'- Internal / incoming / outgoing directed edges: {m["internal_directed"]} / {m["incoming_directed"]} / {m["outgoing_directed"]}',
            f'- Cohesion: {metric(m["cohesion"])}; conductance: {metric(m["conductance"])}; boundary concentration: {metric(m["boundary_concentration"])}',
            f'- Relationship composition: {md(m["relationship_composition"])}',f'- Coverage: {md(m["coverage"])}',
            '', '## Architectural locality','',*locality_notes(m),'', '## Discovery origins','']
        for origin in r['origins']:
            ident=origin['origin']; method=origin['method']; label=clink(ident) if method=='community' else link('seams/'+seams_by_id[ident]['tag'],seams_by_id[ident]['label']) if method=='seam' else filelink(ident)
            lines += [f'- {method}: {label}', '  - Mandatory seeds: '+(', '.join(filelink(i) for i in origin['seeds']) or 'whole community/component'),
                      f'  - Omitted candidates: {len(origin["omitted_candidates"])}', *['    - '+filelink(i) for i in origin['omitted_candidates']]]
            if method=='seam': lines+=['  - Omitted seam dependencies:',*['    '+x for x in edges(origin['omitted_seam_file_edges'])]]
        lines+=['','## Primary files','',*list_files(r['members']),'','## Communities','',*['- '+clink(i) for i in r['communities']]]
        for label,key in [('Incoming-only boundary','incoming_only'),('Outgoing-only boundary','outgoing_only'),('Bidirectional boundary','bidirectional')]:
            lines+=['','## '+label,'',*list_files(m[key])]
        for key,summary in m['dependencies'].items(): lines+=['','## '+key.capitalize()+' dependencies','',*edges(summary['file_edges'])]
        if r['discovery'] is not None:
            d=r['discovery']; lines+=['','## Discovery projection comparison','',f'Internal / incoming / outgoing: {d["internal_directed"]} / {d["incoming_directed"]} / {d["outgoing_directed"]}; external files: {d["distinct_external_files"]}.']
        lines+=['','## Coverage limitations','',*['- '+md(x) for x in audit['limitations']],'- Test context is not evidence of runtime test coverage. Missing edges do not establish independence.']
        (island_root/(r['tag']+'.md')).write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (island_root/'Index.md').write_text('\n'.join(index)+'\n',encoding='utf-8')

def locality_notes(row):
    from measure import locality_scalars
    l = locality_scalars(row)
    lines = ['Observed static workspace relationships, not declared API or required reading.',
             f'- Boundary files: {l["boundary_files"]}; interior files: {len(row["locality"]["interior"])}',
             f'- Incoming / outgoing participation: {l["incoming_permeability"]} / {l["outgoing_permeability"]}',
             f'- Consumed / dependency entities: {l["consumed_entities"]} / {l["dependency_entities"]} (context-specific)',
             f'- Unknown target records: {l["incoming_unknown_targets"]} incoming / {l["outgoing_unknown_targets"]} outgoing',
             '', '| Direction | Hops | Files | Available lines | Unavailable files |',
             '| --- | ---: | ---: | ---: | ---: |']
    for direction, profile in row['locality']['expansion'].items():
        for p in profile:
            lines.append(f'| {direction} | {p["hop"]} | {p["files"]} | {p["source_lines"]} | {p["unavailable_source_files"]} |')
    return lines
