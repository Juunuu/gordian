"""Small independent graph oracles and integration tests. No native Rust engine."""
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import MapError
from graph import project
from analysis import analyse, measurements, partition_levels, validate_analysis, community_id
from snapshot import digest, fingerprint, verify_snapshot, write_json
from vault import write_vault


CLI = Path(__file__).resolve().parents[1]/'gordian'


def fixture(directory):
    """Construct a schema-3 fixture with independent, explicitly prescribed evidence.

    Two compilation contexts, one cross-crate dependency, a reciprocal pair,
    repeated calls, an inactive file, a referenced-only destination, an origin-only
    file, an active isolate and a non-workspace destination. Not HIR output.
    """
    directory.mkdir(); sources=directory/'sources'; sources.mkdir()
    s=dict(schema=3, producers={'fixture':{'compatibility':{'engine':'fixture'}}}, selection={}, status='partial_static', limitations=[],
           omitted_units=[], coverage={}, diagnostics={}, file_coverage=[], diagnostic_sites=[],
           contexts=[], modules=[], files=[], entities=[], relationships=[])
    def row(table, **values):
        r=dict(id=digest(values), **values);s[table].append(r);return r['id']
    cx=row('contexts', producer='fixture',label='Alpha',package='alpha',root='workspace/alpha/a.rs',member=True,anchor={'name':'alpha'},configuration={},deps=[])
    cy=row('contexts', producer='fixture',label='Beta',package='beta',root='workspace/beta/c.rs',member=True,anchor={'name':'beta'},configuration={},deps=[])
    ids={}; paths={}; entities={}; modules={}
    for name, active in [('a',[cx,cy]),('b',[cx]),('c',[cy]),('d',[cy]),('e',[cx]),('f',[]),('g',[]),('o',[]),('x',[cy])]:
        workspace=name!='x'; prefix=('workspace/alpha' if name in 'abefgo' else 'workspace/beta') if workspace else 'dependency/external'
        logical=f'{prefix}/{name}.rs';i=ids[name]=digest(logical)
        # 2 physical lines, with a literal wiki-looking sequence in code.
        data=b'// [[not-a-real-link]]\nfn f() {}'
        s['files'].append(dict(id=i,path=logical,workspace=workspace,generated=False,available=True,language='rust',encoding='utf-8',scope='workspace' if workspace else 'external',roles={'implementation':['captured-target']} if active else {},
            sha256=hashlib.sha256(data).hexdigest() if workspace else None,bytes=len(data) if workspace else None,
            inventoried=workspace,active_contexts=sorted(active),referenced=False))
        if workspace:
            paths[i]=sources/i;paths[i].write_bytes(data)
        for ctx in (cx,cy):
            module=modules[name,ctx]=row('modules', context=ctx,path=[name],source={'file':i,'bytes':[0,1]})
            entities[name,ctx]=row('entities',module=module,context=ctx,kind='function',name=name,qualified=name+'::'+name,source={'file':i,'bytes':[0,1]})
    def edge(a,b,ctx,kind,at=1,dest_context=None,resolution='resolved'):
        return row('relationships',kind=kind,facets={'call':['behaviour'],'method':['behaviour'],'type':['structure'],'import':['api']}[kind],context=ctx,owner=entities[a,ctx],target=entities[b,dest_context or ctx] if b else None,
            site={'file':ids[a],'bytes':[at,at+1]},target_site=None,from_file=ids[a],to_file=ids[b] if b else None,resolution=resolution,evidence={})
    ev={}
    for name,args in [('call1',('a','b',cx,'call')),('call2',('a','b',cx,'call',2)),('type',('a','b',cy,'type')),
                      ('reverse',('b','a',cx,'method')),('cross',('b','c',cx,'type',1,cy)),
                      ('cd',('c','d',cy,'call')),('dc',('d','c',cy,'import')),('ref',('a','g',cx,'import')),
                      ('origin',('o','b',cx,'method')),('external',('a','x',cx,'call',1,cy)),('self',('a','a',cx,'call'))]:
        ev[name]=edge(*args)
    ev['unresolved']=edge('a',None,cx,'call',resolution='unresolved')
    for f in s['files']:
        f['referenced']=any(r['to_file']==f['id'] for r in s['relationships'])
    s['file_coverage']=[dict(module=modules['a',cx],context=cx,site={'file':ids['a'],'bytes':[0,1]},considered=7,unresolved=2,diagnostic_count=0,other_diagnostics=0,macro_errors=0),
                        dict(module=modules['a',cy],context=cy,site={'file':ids['a'],'bytes':[0,1]},considered=3,unresolved=1,diagnostic_count=1,other_diagnostics=0,macro_errors=1)]
    for table in ('contexts','modules','files','entities','relationships'):s[table].sort(key=lambda r:r['id'])
    verify_snapshot(s);write_json(directory/'snapshot.json',s)
    return s,paths,ids,cx,cy,ev


def edge_map(g):return {(e['source'],e['target']):e for e in g['edges']}


class Analysis(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.root=Path(td.name);self.bundle=self.root/'bundle'
        self.s,self.paths,self.ids,self.cx,self.cy,self.ev=fixture(self.bundle)

    def test_locality_observed_direction_and_reach(self):
        from measure import prepare, scope, locality_scalars
        i = self.ids
        graph = project(self.s)
        index = prepare(self.s, graph, self.paths)
        row = scope(index, {i['a'], i['b']})
        loc = row['locality']
        self.assertEqual(loc['incoming_boundary'], [i['b']])
        self.assertEqual(loc['outgoing_boundary'], sorted([i['a'], i['b']]))
        self.assertEqual(loc['interior'], [])
        self.assertEqual(loc['incoming_permeability'], .5)
        self.assertEqual(loc['outgoing_permeability'], 1)
        self.assertEqual(len(loc['interface']['incoming']['targets']), 1)
        self.assertEqual(len(loc['interface']['outgoing']['targets']), 2)
        self.assertEqual([p['files'] for p in loc['expansion']['incoming']], [2,3,3,3])
        self.assertEqual([p['files'] for p in loc['expansion']['outgoing']], [2,4,5,5])
        self.assertEqual([p['files'] for p in loc['expansion']['combined']], [2,5,6,6])
        self.assertEqual(locality_scalars(row)['combined_2hop_lines'], 12)
        isolated = scope(index, {i['e']})['locality']
        self.assertEqual(isolated['interior'], [i['e']])
        self.assertEqual(isolated['permeability'], 0)
        self.assertEqual([p['files'] for p in isolated['expansion']['combined']], [1,1,1,1])
        filtered = scope(prepare(self.s, project(self.s, lens='behaviour'), self.paths), {i['a'],i['b']})['locality']
        self.assertEqual(filtered['interface']['outgoing']['targets'], [])

    def test_filter_before_aggregation(self):
        a,b=self.ids['a'],self.ids['b']
        # a->b has a behavioural edge only in alpha and type only in beta.
        g=project(self.s,'behaviour',[self.cy]);self.assertNotIn((a,b),edge_map(g))
        e=edge_map(project(self.s,'behaviour',[self.cx]))[a,b]
        self.assertEqual(e['evidence'],sorted([self.ev['call1'],self.ev['call2']]))
        self.assertEqual(e['contexts'],[self.cx]);self.assertEqual(e['kinds'],['call'])
        e=edge_map(project(self.s,'structure',[self.cy]))[a,b]
        self.assertEqual(e['evidence'],[self.ev['type']])
        self.assertEqual(project(self.s,kinds=['call'])['edges'],[e for e in project(self.s,'behaviour')['edges'] if e['kinds']==['call']])
        with self.assertRaises(MapError):project(self.s,contexts=['missing'])
        self.assertEqual(project(self.s,kinds=['fabricated'])['edges'],[])
        with self.assertRaises(MapError):project(self.s,'api',kinds=['call'])

    def test_cross_crate_and_status(self):
        g=project(self.s,contexts=[self.cx]);i=self.ids
        self.assertIn((i['b'],i['c']),edge_map(g))
        self.assertEqual(g['nodes'][i['c']]['status'],'referenced')
        self.assertFalse(g['nodes'][i['c']]['active_contexts'])
        self.assertEqual(g['nodes'][i['d']]['status'],'inactive')
        self.assertEqual(g['nodes'][i['e']]['status'],'isolated')
        self.assertEqual(g['nodes'][i['f']]['status'],'inactive')
        self.assertEqual(g['nodes'][i['g']]['status'],'referenced')
        self.assertTrue(g['nodes'][i['g']]['referenced'])
        self.assertEqual(g['nodes'][i['o']]['status'],'referenced')
        self.assertFalse(g['nodes'][i['o']]['referenced']);self.assertTrue(g['nodes'][i['o']]['originating'])
        self.assertNotIn(i['x'],g['nodes'])
        self.assertEqual(project(self.s,contexts=[])['edges'],[])
        self.assertTrue(all(n['status']=='inactive' for n in project(self.s,contexts=[])['nodes'].values()))
        self.assertEqual(project(self.s,'api')['edges'],project(self.s,kinds=['import'])['edges'])

    def test_combined_preserves_directed_edges(self):
        # Independently specified legitimate P0 pairs; unresolved, external and self excluded.
        i=self.ids;g=project(self.s)
        self.assertEqual(set(edge_map(g)),{(i[a],i[b]) for a,b in [('a','b'),('b','a'),('b','c'),('c','d'),('d','c'),('a','g'),('o','b')]})
        self.assertEqual(len(edge_map(g)[i['a'],i['b']]['evidence']),3)
        self.assertEqual(sum(len(e['evidence']) for e in g['edges']),9)

    def test_oracle_measurements_and_quotient(self):
        g=project(self.s);i=self.ids
        groups=sorted([sorted(i[k] for k in 'abgo'),sorted(i[k] for k in 'cd'),[i['e']]])
        level=measurements(self.s,g,self.paths,[groups])[0]
        first=next(c for c in level['communities'] if i['a'] in c['members'])
        second=next(c for c in level['communities'] if i['c'] in c['members'])
        isolated=next(c for c in level['communities'] if i['e'] in c['members'])
        self.assertEqual((first['internal_directed'],first['incoming_directed'],first['outgoing_directed']),(4,0,1))
        self.assertEqual((first['undirected_internal'],first['undirected_cut']),(3,1))
        self.assertEqual(first['source_lines'],8);self.assertEqual(first['distinct_external_files'],1)
        self.assertEqual(first['relationship_composition']['internal'],{'call':2,'type':1,'method':2,'import':1})
        self.assertAlmostEqual(first['cohesion'],1/3);self.assertAlmostEqual(first['conductance'],1/3)
        self.assertEqual(first['coverage']['considered'],10);self.assertEqual(first['coverage_by_context'][self.cx]['considered'],7)
        self.assertEqual(second['internal_directed'],2);self.assertEqual(second['undirected_internal'],1)
        self.assertEqual(second['cohesion'],1);self.assertAlmostEqual(second['conductance'],1/3)
        self.assertIsNone(isolated['cohesion']);self.assertIsNone(isolated['conductance'])
        self.assertEqual(level['quotient'],[dict(source=first['id'],target=second['id'],file_edges=[[i['b'],i['c']]],kinds=['type'],contexts=[self.cx],directed_count=1,evidence_count=1)])
        # A different valid partition with reciprocal boundary directions.
        parts=sorted([[i['a']],[i['b']],[i['c']],[i['d']],[i['e']],[i['g']],[i['o']]])
        qs=measurements(self.s,g,self.paths,[parts])[0]['quotient']
        forward=next(q for q in qs if q['source']==community_id([i['a']]) and q['target']==community_id([i['b']]))
        backward=next(q for q in qs if q['source']==forward['target'] and q['target']==forward['source'])
        self.assertEqual(forward['evidence_count'],3);self.assertEqual(backward['evidence_count'],1)
        self.assertEqual(forward['directed_count'],1);self.assertEqual(backward['directed_count'],1)
        p1,p2=sorted(i[k] for k in 'ac'),sorted(i[k] for k in 'bdgo')
        qs=measurements(self.s,g,self.paths,[sorted([p1,p2,[i['e']]])])[0]['quotient']
        fwd=next(q for q in qs if q['source']==community_id(p1))
        rev=next(q for q in qs if q['source']==community_id(p2))
        self.assertEqual((fwd['directed_count'],fwd['evidence_count'],fwd['kinds']),(3,5,['call','import','type']))
        self.assertEqual((rev['directed_count'],rev['evidence_count'],rev['kinds']),(3,3,['import','method','type']))
        self.assertEqual(set(map(tuple,fwd['file_edges'])),{(i['a'],i['b']),(i['c'],i['d']),(i['a'],i['g'])})

    def test_connected_components_and_determinism(self):
        # Two disconnected triangles plus an isolate cannot be merged.
        nodes={i:{'status':'isolated' if i=='z' else 'active'} for i in 'abcdefz'}
        pairs=[('a','b'),('a','c'),('b','c'),('d','e'),('d','f'),('e','f')]
        graph={'nodes':nodes,'edges':[dict(source=a,target=b,evidence=['x']) for a,b in pairs]}
        expected=[[['a','b','c'],['d','e','f'],['z']]]
        self.assertEqual(partition_levels(graph),expected)
        graph['edges'] += [dict(source=b,target=a,evidence=['x','y','z']) for a,b in pairs]
        self.assertEqual(partition_levels(graph),expected)
        graph['edges'].reverse();graph['nodes']=dict(reversed(list(nodes.items())))
        self.assertEqual(partition_levels(graph),expected)
        self.assertEqual(partition_levels({'nodes':{},'edges':[]}),[[]])
        self.assertEqual(partition_levels({'nodes':{'a':{'status':'inactive'}},'edges':[]}),[[]])
        self.assertEqual(partition_levels({'nodes':{'a':{'status':'isolated'}},'edges':[]}),[[['a']]])

    def test_membership_determinism_and_compatibility(self):
        g=project(self.s);a=analyse(self.s,g,self.paths)
        for level in a['levels']:
            flat=[i for c in level['communities'] for i in c['members']]
            self.assertEqual(len(flat),len(set(flat)))
            self.assertEqual(set(flat),{i for i,n in g['nodes'].items() if n['status']!='inactive'})
            for c in level['communities']:self.assertEqual(c['id'],community_id(c['members']))
        shuffled=copy.deepcopy(self.s);rng=random.Random(9)
        for key in ('contexts','modules','files','entities','relationships','file_coverage'):rng.shuffle(shuffled[key])
        for f in shuffled['files']:rng.shuffle(f['active_contexts'])
        self.assertEqual(fingerprint(self.s),fingerprint(shuffled));self.assertEqual(g,project(shuffled))
        self.assertEqual(a,analyse(shuffled,project(shuffled),self.paths))
        self.assertEqual(g,validate_analysis(shuffled,self.paths,a))
        changed=copy.deepcopy(self.s);changed['selection']={'different':True}
        with self.assertRaises(MapError):validate_analysis(changed,self.paths,a)
        tampered=copy.deepcopy(a);tampered['levels'][0]['communities'][0]['source_lines']+=1
        with self.assertRaises(MapError):validate_analysis(self.s,self.paths,tampered)
        tampered=copy.deepcopy(a);tampered['dependency_version']='0.0.0'
        with self.assertRaises(MapError):validate_analysis(self.s,self.paths,tampered)
        for field in ('weighting','hierarchy','naming'):
            tampered=copy.deepcopy(a);tampered[field]='old'
            with self.assertRaises(MapError):validate_analysis(self.s,self.paths,tampered)
        for bad in (0,-1,float('nan'),float('inf')):
            with self.assertRaises(MapError):analyse(self.s,g,self.paths,resolution=bad)

    def test_multilevel_and_resolution(self):
        # Four dense subsystems in two systems, with a weak external bridge.
        nodes={str(i):{'status':'active'} for i in range(32)}
        w={}
        for k in range(4):
            members=range(k*8,(k+1)*8)
            for a in members:
                for b in members:
                    if a!=b: w[str(a),str(b)]=1.0
        for a,b in [(0,8),(16,24)]:
            for i in range(8):
                for j in range(8):
                    w[str(a+i),str(b+j)]=w[str(b+j),str(a+i)]=.35
        w['0','16']=.001
        graph={'nodes':nodes,'edges':[dict(source=a,target=b) for a,b in w]}
        levels=partition_levels(graph,weighted=w)
        self.assertGreaterEqual(len(levels),2)
        self.assertEqual({frozenset(g) for g in levels[-1]},
                         {frozenset(map(str,range(16))),frozenset(map(str,range(16,32)))})
        self.assertEqual({frozenset(g) for g in levels[0]},
                         {frozenset(map(str,range(k*8,(k+1)*8))) for k in range(4)})
        for previous,current in zip(levels,levels[1:]):
            self.assertTrue(all(any(set(g)<=set(h) for h in current) for g in previous))
        self.assertEqual(levels,partition_levels(graph,weighted=dict(reversed(list(w.items())))))

    def test_affinity_context_deduplication_and_seams(self):
        from affinity import weights, index_weights, separation
        nodes={i:{'status':'active'} for i in 'abcd'}
        graph={'nodes':nodes,'edges':[dict(source='a',target='b',evidence=['1']),
                                     dict(source='c',target='b',evidence=['2']),
                                     dict(source='a',target='d',evidence=['3'])]}
        relations={i:dict(target='x',facets=['behaviour'],resolution='resolved') for i in ['1','2','3','4']}
        entities={'x':dict(name='work',kind='function',source={'file':'b','bytes':[0,1]})}
        w=weights(graph,relations,entities)
        graph['edges'][0]['evidence'].append('4')
        self.assertEqual(weights(graph,relations,entities),w)
        self.assertLess(w['a','b'],w['a','d'])
        relations['3']['resolution']='contract'
        self.assertLess(weights(graph,relations,entities)['a','d'],w['a','d'])
        stats=separation(index_weights(w),['a','b'])
        self.assertAlmostEqual(stats['affinity_internal'],w['a','b'])
        self.assertAlmostEqual(stats['affinity_cut'],w['a','d']+w['c','b'])
        self.assertGreater(stats['affinity_retention'],0)
        self.assertLess(stats['affinity_retention'],1)

    def test_shared_provider_does_not_erase_subsystems(self):
        from affinity import weights
        left, right = list('abcd'), list('efgh')
        nodes={i:{'status':'active'} for i in left+right+['hub']}
        pairs=[(a,b) for group in (left,right) for a in group for b in group if a!=b]
        pairs.extend((a,'hub') for a in left+right)
        graph={'nodes':nodes,'edges':[dict(source=a,target=b,evidence=[str(k)]) for k,(a,b) in enumerate(pairs)]}
        relations={str(k):dict(facets=['api' if b=='hub' else 'behaviour'],resolution='resolved') for k,(a,b) in enumerate(pairs)}
        w=weights(graph,relations)
        top=partition_levels(graph,weighted=w)[-1]
        owner={i:k for k,g in enumerate(top) for i in g}
        self.assertEqual(len({owner[i] for i in left}),1)
        self.assertEqual(len({owner[i] for i in right}),1)
        self.assertNotEqual(owner[left[0]],owner[right[0]])
        self.assertEqual(set(w),set(pairs))

    def test_origin_and_source_validation(self):
        s=copy.deepcopy(self.s)
        r=next(r for r in s['relationships'] if r['id']==self.ev['call1']);r['context']=self.cy
        r['id']=digest({k:v for k,v in r.items() if k!='id'})
        with self.assertRaises(MapError):verify_snapshot(s)
        s=copy.deepcopy(self.s);f=next(f for f in s['files'] if f['id']==self.ids['a']);f['sha256']=None
        with self.assertRaises(MapError):verify_snapshot(s)

    def test_empty_analysis(self):
        g=project(self.s,contexts=[]);a=analyse(self.s,g,self.paths)
        self.assertEqual(a['levels'],[{'communities':[],'quotient':[]}])
        self.assertEqual(g,validate_analysis(self.s,self.paths,a))
        out=self.root/'empty';write_vault(out,self.s,g,self.paths,a)
        self.assertTrue((out/'communities/Index.md').is_file())

    def test_grouped_vault_and_cli_offline(self):
        # PATH excludes Cargo, rust-analyzer and other executables. Python is invoked
        # by absolute path. -S additionally proves verify/export don't need NetworkX.
        env=dict(os.environ,PATH=str(self.root/'no-programs'),PYTHONHASHSEED='7')
        def cli(*args,site=True,ok=True):
            proc=subprocess.run([sys.executable,*([] if site else ['-S']),str(CLI),*map(str,args)],env=env,capture_output=True,text=True)
            self.assertEqual(proc.returncode==0,ok,proc.stderr);return proc
        ap=self.root/'analysis.json';out=self.root/'vault'
        cli('analyse',self.bundle,'--lens','behaviour','--output',ap)
        cli('verify',self.bundle,'--analysis',ap,site=False)
        cli('export',self.bundle,'--analysis',ap,'--output',out,site=False)
        cli('export',self.bundle,'--analysis',ap,'--lens','structure','--output',self.root/'bad',ok=False)
        cli('export',self.bundle,'--analysis',ap,'--level','99','--output',self.root/'bad',ok=False)
        cli('analyse',self.bundle,'--lens','behaviour','--output',ap,ok=False)
        # Repeat under another hash seed; no incidental hash-based partition order.
        ap2=self.root/'analysis2.json';env['PYTHONHASHSEED']='90'
        cli('analyse',self.bundle,'--lens','behaviour','--output',ap2)
        self.assertEqual(ap.read_bytes(),ap2.read_bytes())
        result=json.loads(ap.read_text());graph=json.loads((out/'dependencies.json').read_text());notes=graph.pop('notes')
        self.assertEqual(graph,project(self.s,'behaviour'))
        config=json.loads((out/'.obsidian/graph.json').read_text())
        self.assertEqual(config['search'],'path:files/');self.assertTrue(config['showOrphans'])
        membership={i:c['id'] for c in result['levels'][-1]['communities'] for i in c['members']}
        targets={str(p.relative_to(out)).removesuffix('.md') for p in out.rglob('*.md')}
        for p in out.rglob('*.md'):
            text=p.read_text();header=text.split('\n## Source\n',1)[0]
            for target in re.findall(r'\[\[([^|\]]+)(?:\|[^\]]*)?\]\]',header):
                self.assertIn(target,targets,(p,target))
        for i,path in notes.items():
            text=(out/path).read_text();header=text.split('\n## Source\n',1)[0]
            expected={notes[e['target']].removesuffix('.md') for e in graph['edges'] if i==e['source']}
            actual={v for v in re.findall(r'\[\[([^|\]]+)\|',header) if v.startswith('files/')};self.assertEqual(actual,expected)
            self.assertIn(json.dumps(membership.get(i)),next(l for l in header.splitlines() if l.startswith('community_id:')))
            self.assertIn(self.paths[i].read_text(),text)
        self.assertEqual(self.s,json.loads((self.bundle/'snapshot.json').read_text()))


if __name__=='__main__':unittest.main()
