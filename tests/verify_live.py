"""Independent expected relationships for native runs (does not generate expectations from HIR)."""
import json
import sys
from pathlib import Path


def verify(path,fixture):
    s=json.loads((Path(path)/'snapshot.json').read_text());g=json.loads((Path(path)/'vault/dependencies.json').read_text())
    es={e['id']:e for e in s['entities']};fs={f['id']:f['path'] for f in s['files']};cs={c['id']:c for c in s['contexts']}
    rels=s['relationships']; edges={(fs[e['source']],fs[e['target']]):set(e['kinds']) for e in g['edges']}
    def links(source,dest,kind=None):
        return any(a.endswith(source) and b.endswith(dest) and (kind is None or kind in kinds) for (a,b),kinds in edges.items())
    def calls(owner,dest,file=None):
        return [r for r in rels if r['kind'] in ('call','method','operator_method') and r['owner'] and r['target'] and
                es[r['owner']]['name']==owner and es[r['target']]['name']==dest and (file is None or fs.get(r['to_file'],'').endswith(file))]
    if fixture=='structural':
        assert links('worker.rs','socket.rs','type'),'Missing field type dependency'
        assert links('worker.rs','contract.rs','type'),'Missing generic bound dependency'
        assert links('worker.rs','socket.rs','field_reference'),'Missing field access'
        assert any(r['kind']=='reference' and r['target'] and es[r['target']]['name']=='LIMIT' and fs.get(r['from_file'],'').endswith('worker.rs') for r in rels),'Missing constant reference'
        assert links('bridge.rs','socket.rs','reexport'),'Missing re-export'
        assert links('bridge.rs','contract.rs','implements'),'Missing trait implementation'
        assert not links('worker.rs','hidden.rs'),'Inactive branch created an edge'
    elif fixture=='original':
        assert calls('direct','send','engine/src/state.rs')
        assert calls('local','send','client/src/state.rs')
        assert calls('expanded','send','engine/src/state.rs')
        assert not calls('callback','send')
        assert any(r['kind']=='call' and r['resolution']=='indirect' and r['owner'] and es[r['owner']]['name']=='indirect' for r in rels)
        assert any(r['resolution']=='contract' for r in calls('generic','send','engine/src/api.rs'))
        assert any(r['resolution']=='contract' for r in calls('dynamic','send','engine/src/api.rs'))
    elif fixture=='extended':
        assert calls('macro_nested','work') and calls('macro_nested','other')
        assert calls('macro_proc','work')
        assert calls('operator','add')
        assert calls('run','dispatch','client/src/one.rs') and calls('run','dispatch','client/src/two.rs')
        assert any(r['kind']=='includes_source' for r in rels)
        routes=[r for r in rels if r['kind']=='type' and r['target'] and es[r['target']]['name']=='Route' and fs.get(r['from_file'],'').endswith('client/src/shared.rs')]
        assert any(fs.get(r['to_file'],'').endswith('client/src/one.rs') and cs[r['context']]['metadata']['target_name'] in ('hir_client','hir-client','one') for r in routes)
        assert any(fs.get(r['to_file'],'').endswith('client/src/two.rs') and cs[r['context']]['metadata']['target_name']=='two' for r in routes)
    elif fixture=='contexts':
        assert any(not cs[r['context']]['metadata']['test'] for r in calls('route','ordinary'))
        assert any(cs[r['context']]['metadata']['test'] for r in calls('route','unit'))
        assert all(not cs[es[r['target']]['context']]['metadata']['test'] for r in calls('check_integration','ordinary'))
        assert calls('check_integration','ordinary')
        assert calls('build_route','cfg_yes')
    else: raise ValueError(fixture)
    # Every graph edge is backed by evidence present in the canonical snapshot.
    ids={r['id'] for r in rels}
    for e in g['edges']:
        assert e['evidence'] and set(e['evidence'])<=ids
        assert (Path(path)/'vault'/g['notes'][e['source']]).is_file()
        assert (Path(path)/'vault'/g['notes'][e['target']]).is_file()
    print('PASS native witness checks:',fixture)

if __name__=='__main__':verify(sys.argv[1],sys.argv[2])
