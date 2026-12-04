"""Deterministic display names, independent of membership identity."""
from collections import Counter, defaultdict
import re
from math import log1p
from affinity import GENERIC_ROOTS
from graph import selected_contexts
from snapshot import site_file
from evidence import Evidence


def module_paths(snapshot, graph, evidence=None):
    chosen=set(selected_contexts(snapshot,graph))
    evidence=evidence or Evidence(snapshot)
    contexts = {i:c for i,c in evidence.contexts.items() if i in chosen}
    result = defaultdict(set)
    for m in snapshot['modules']:
        i=site_file(m['source']); c=contexts.get(m['context'])
        if i in graph['nodes'] and c:
            result[i].add((c.get('package') or c['root'], *m['path']))
    return result


def physical(path):
    parts=path.split('/')
    if parts[0] in ('workspace','member'): parts=parts[1:]
    return tuple(parts)


def display(members, files, modules, words=None):
    members=sorted(members)
    semantic={i:modules.get(i,()) for i in members}
    # One vote per file per prefix, even with multiple compilation contexts.
    observed=sum(bool(v) for v in semantic.values())
    fallback=observed*10 < len(members)*7
    paths={i:{physical(files[i]['path'])} for i in members} if fallback else semantic
    counts=Counter(p for choices in paths.values() for p in {v[:j] for v in choices for j in range(1,len(v)+1)})
    roots=sorted((p[0] for p in counts if len(p)==1 and counts[p]*5>=len(members)), key=lambda p:(-counts[(p,)],p))
    dominant=[p for p,n in counts.items() if n*10>=len(members)*7]
    if len(members)==1:
        # Multiple module interpretations are not collapsed to an arbitrary one.
        choices=paths[members[0]]
        if len(choices)==1:
            p=next(iter(choices)); label=p[0]+(' · '+' / '.join(p[1:]) if len(p)>1 else '')
            if len(p)==1: label+=' · '+files[members[0]]['path'].rsplit('/',1)[-1]
        else:
            label=' / '.join(physical(files[members[0]]['path'])); fallback=True
    elif len(roots)>1:
        label=' + '.join(roots)
    elif dominant:
        p=min(dominant,key=lambda p:(-len(p),-counts[p],p))
        if len(p)>1: label=p[0]+' · '+' / '.join(p[1:])
        else:
            branches=sorted((q[1] for q,n in counts.items() if len(q)==2 and q[:1]==p and n*5>=len(members)))
            label=p[0]+' · '+(' + '.join(branches) if len(branches)>1 else 'Mixed modules')
    else:
        label=' + '.join(roots) if roots else 'Mixed modules'
        if len(roots)==1: label+=' · Mixed modules'
    if 'Mixed modules' in label or (len(members) > 1 and label.split(' · ')[0] in GENERIC_ROOTS):
        label = distinctive(members, files, words or vocabulary(files, modules))
        return dict(label=label, label_basis='source vocabulary' if fallback else 'semantic and source vocabulary')
    return dict(label=label or 'Unnamed scope', label_basis='source hierarchy' if fallback else 'semantic modules')


# Generic structural words do not distinguish architectural responsibilities.
STOP = {'workspace','root','src','lib','mod','index','main','init','impl','implementation',
        'test','tests','fixture','fixtures','type','types','get','set','new','self','common',
        'public','private','internal','function','class','module','const','value','data'}


def tokens(value):
    value = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', value)
    value = re.sub(r'([A-Z])([A-Z][a-z])', r'\1 \2', value)
    return {s for s in re.findall(r'[a-z][a-z0-9]+', value.lower()) if s not in STOP}


def vocabulary(files, modules, ev=None, graph=None):
    """One bounded vote per token per file, stronger for module/file names.
    Entity vocabulary is selected by the same observation contexts.
    """
    ids = sorted(graph['nodes'] if graph is not None else files)
    chosen = set(selected_contexts(ev.snapshot, graph)) if ev is not None and graph is not None else set()
    documents = {}
    for i in ids:
        path = physical(files[i]['path'])
        stem = path[-1].rsplit('.',1)[0] if path else ''
        named = tokens(stem)
        for p in modules.get(i, ()):
            for part in p:
                if part not in GENERIC_ROOTS:
                    named.update(tokens(part))
        terms = {t: 3 for t in named}
        if ev is not None:
            for entity in ev.entities_by_file.get(i, ()):
                if entity.get('context') in chosen:
                    for t in tokens(entity.get('name') or ''):
                        terms.setdefault(t, 1)
        documents[i] = terms
    df = Counter(t for terms in documents.values() for t in terms)
    return documents, df


def distinctive(members, files, words):
    docs, df = words
    members = sorted(members)
    counts, support = Counter(), Counter()
    for i in members:
        for t, w in docs.get(i, {}).items():
            counts[t] += w
            support[t] += 1
    def score(t):
        # Prefer broad local support and source/module vocabulary; discount
        # ubiquitous words and terms predominantly outside this community.
        return counts[t] * log1p(len(docs) / df[t]) * (support[t] / df[t]) ** .5
    ranked = sorted(counts, key=lambda t: (-score(t), -support[t], t))
    picked = []
    covered = set()
    for t in ranked:
        hits = {i for i in members if t in docs.get(i, {})}
        if picked and not hits - covered:
            continue
        picked.append(t)
        covered.update(hits)
        if len(picked) == 3 or (len(picked) >= 2 and len(covered) * 4 >= len(members) * 3):
            break
    if picked:
        return ' + '.join(picked)
    stems = sorted({files[i]['path'].rsplit('/',1)[-1] for i in members})
    return ' + '.join(stems[:3])


def community_names(partition, files, modules, words):
    rows = []
    for members in partition:
        row = display(members, files, modules, words)
        rows.append(row)
    counts = Counter(r['label'] for r in rows)
    for members, row in zip(partition, rows):
        if counts[row['label']] > 1:
            anchor = min(files[i]['path'].removeprefix('workspace/') for i in members)
            row['label'] += ' · ' + anchor
            row['label_basis'] += ' + representative membership path'
    return rows


def assign_tags(rows):
    groups=defaultdict(list)
    for r in rows:
        base=re.sub(r'[^a-z0-9_-]+','-',r['label'].lower()).strip('-_')[:80].rstrip('-_') or 'scope'
        groups[base].append(r)
    # Reserve all natural names before choosing suffixes.
    reserved={'index','con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}
    used=set(groups)|reserved
    for base, group in sorted(groups.items()):
        for j,r in enumerate(sorted(group,key=lambda r:r['id'])):
            tag=base
            if j or base in reserved:
                n=8
                tag=base+'-'+r['id'].split('-',1)[-1][:n]
                while tag in used:
                    n+=4; tag=base+'-'+r['id'].split('-',1)[-1][:n]
                    if n>64: raise ValueError('Navigation tag collision')
                used.add(tag)
            r['tag']=tag


def composition(members, modules):
    """Non-exclusive per-file semantic membership counts; no path guesses."""
    packages=Counter(); branches=Counter(); unknown=0
    for i in sorted(members):
        choices=modules.get(i,())
        if not choices:unknown+=1
        packages.update({p[0] for p in choices if p})
        branches.update({'::'.join(p[:2]) for p in choices if p})
    return dict(packages=dict(sorted(packages.items())),modules=dict(sorted(branches.items())),unknown=unknown)


def island_display(members, files, modules, origins):
    name=display(members,files,modules)
    seeds=sorted({i for origin in origins for i in origin['seeds']},key=lambda i:files[i]['path'])
    if seeds:
        # A seed describes how the island was selected, not a responsibility claim.
        paths=[' / '.join(physical(files[i]['path'])) for i in seeds]
        name['label']+=' · seed '+ ' + '.join(paths)
        name['label_basis']+=' + captured discovery seed'
    return name
