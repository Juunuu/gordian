"""Resolve Tauri command contracts from semantic invocation and macro evidence."""
from collections import defaultdict
from pathlib import PurePosixPath
import re
from snapshot import site_file

NAME = 'tauri.command'
VERSION = 1
PRODUCERS = {'ecmascript','rust'}
FACETS = ['api','behaviour']
# Deliberately narrow: qualified, aliased, renamed and computed handler entries
# are not guessed. The macro itself must have a resolved Tauri definition.
HANDLER = re.compile(r'(?:tauri\s*::\s*)?generate_handler\s*!\s*\[\s*((?:[A-Za-z_][A-Za-z_0-9]*\s*,\s*)*[A-Za-z_][A-Za-z_0-9]*\s*,?)?\s*\]')
COMMAND = re.compile(rb'#\s*\[\s*tauri\s*::\s*command\s*\]\s*(?:(?:pub(?:\s*\([^)]*\))?|async|unsafe|const)\s+)*fn\s+([A-Za-z_][A-Za-z_0-9]*)\b')


def applicable(producers):
    return (PRODUCERS <= producers.keys() and
            producers['ecmascript']['compatibility'].get('boundary_facts',{}).get(NAME) == VERSION)


def application(path):
    parts = PurePosixPath(path).parts
    if 'src-tauri' not in parts:
        return None
    i = parts.index('src-tauri')
    return parts[:i] if i and i+1 < len(parts) else None


def command_site(obs, entity):
    site = obs.literal(entity['source'])
    if not site or site_file(entity['source']) != site['file']:
        return None
    start,end = site['bytes']
    data = obs.source(site['file'])
    # The HIR range can start after an attribute. Only an immediately adjacent,
    # literal, unparameterized command attribute is accepted.
    prefix = max(0,start-512)
    segment = data[prefix:min(len(data),max(end,start+128))]
    for match in COMMAND.finditer(segment):
        a,b = prefix+match.start(), prefix+match.end()
        # Do not mistake a commented-out attribute for a real one. An exact
        # semantic declaration start is authoritative; otherwise the attribute
        # must start its own line and be immediately followed by this fn.
        line = data.rfind(b'\n',0,a)+1
        if a <= start < b and (a == start or not data[line:a].strip()) and match[1].decode() == entity['name']:
            return {'file':site['file'],'bytes':[a,b]}
    return None


def registry(obs):
    functions, handlers = defaultdict(list), defaultdict(list)
    apps = set()
    for file in obs.by_path.values():
        if file['language'] == 'rust' and (app:=application(file['path'])):
            apps.add(app)
    for e in obs.entities.values():
        if e['kind'] != 'function' or obs.producer(e['context']) != 'rust':
            continue
        site = obs.literal(e['source'])
        if site and application(obs.files[site['file']]['path']):
            functions[e['context'],e['module'],e['name']].append(e)
    # Identify the actual Builder method through its semantic target and
    # retain its enclosing source range. A generated handler alone is not
    # evidence of its registration on a Builder.
    for r in obs.relationships:
        if r['resolution'] not in ('resolved','contract') or not obs.workspace_origin(r,'rust'):
            continue
        target = obs.entities.get(r['target'],{})
        tc = obs.contexts.get(target.get('context'),{})
        if target.get('name') == 'invoke_handler' and tc.get('package') == 'tauri' and not tc.get('member'):
            site = obs.literal(r['site'])
            if site:
                handlers[r['context'],r['owner'],site['file']].append(site)
    result = defaultdict(list)
    for r in obs.relationships:
        if r['kind'] != 'expands_macro' or not obs.workspace_origin(r,'rust'):
            continue
        ref = r['evidence'].get('references',{}).get('defining_context',{})
        ctx = obs.contexts.get(ref.get('id'),{})
        if ctx.get('package') not in ('tauri','tauri-macros','tauri_macros') or ctx.get('member'):
            continue
        site = obs.literal(r['site'])
        owner = obs.entities.get(r['owner'],{})
        app = application(obs.files[r['from_file']]['path'])
        text = obs.text(site)
        match = HANDLER.fullmatch(text.strip()) if text is not None else None
        if not app or not match or not owner or owner.get('module') is None:
            continue
        a,b = site['bytes']
        enclosing = [s for s in handlers[r['context'],r['owner'],site['file']]
                     if s['bytes'][0] <= a and b <= s['bytes'][1]]
        if not enclosing:
            continue
        call = min(enclosing,key=lambda s:(s['bytes'][1]-s['bytes'][0],s['bytes']))
        # Require the macro as the direct argument, not an arbitrary occurrence
        # somewhere in the method's receiver or nested code.
        before = obs.source(site['file'])[call['bytes'][0]:a]
        after = obs.source(site['file'])[b:call['bytes'][1]]
        if not re.search(rb'\.\s*invoke_handler\s*\(\s*$',before) or not re.fullmatch(rb'\s*\)',after):
            continue
        for name in (v.strip() for v in (match[1] or '').split(',') if v.strip()):
            for e in functions[r['context'],owner['module'],name]:
                command = command_site(obs,e)
                if command:
                    result[app,name].append((e,command,site,call,ref['id']))
    return apps,result


def resolve(obs):
    from . import reference
    apps,registered = registry(obs)
    for r in obs.relationships:
        fact = r['evidence'].get('metadata',{}).get('boundary_candidate',{})
        if fact.get('mechanism') != NAME or not obs.workspace_origin(r,'ecmascript'):
            continue
        path = PurePosixPath(obs.files[r['from_file']]['path']).parts
        scopes = [app for app in apps if path[:len(app)] == app]
        app = max(scopes,key=len) if scopes else None
        candidates = registered.get((app,fact.get('selector')),[])
        # Repeated compiler contexts may observe the same literal definition.
        # Distinct definitions are ambiguous even when they share a name.
        groups = defaultdict(list)
        for entry in candidates:
            command = entry[1]
            groups[command['file'],tuple(command['bytes'])].append(entry)
        target = dest = None
        evidence = {'metadata':{'candidate_definitions':len(groups)},'references':{},'locations':{}}
        if len(groups) == 1:
            entries = sorted(next(iter(groups.values())),key=lambda e:(e[0]['id'],e[2]['bytes']))
            ids = sorted({entry[0]['id'] for entry in entries})
            target = ids[0] if len(ids)==1 else None
            dest = entries[0][1]
            evidence['locations']['command_declaration'] = dest
            for i,(e,_,registration,call,macro_context) in enumerate(entries):
                evidence['locations']['handler_'+str(i)] = registration
                evidence['locations']['registration_'+str(i)] = call
                evidence['references']['command_'+str(i)] = reference('entities',e['id'])
                evidence['references']['macro_context_'+str(i)] = reference('contexts',macro_context)
                evidence['references']['destination_context_'+str(i)] = reference('contexts',e['context'])
        yield r,fact,target,dest,evidence
