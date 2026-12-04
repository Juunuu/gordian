"""P2 oracles: small independent graphs, actual bundle CLI, no native HIR claim."""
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
from test_analysis import fixture, CLI
from common import MapError
from graph import project
from analysis import analyse, measurements, community_id, validate_analysis
from audit import discover, topology, validate_audit, grow
from measure import prepare, scope, evidence_ids
from naming import display, assign_tags
from snapshot import digest, write_json, verify_snapshot
from vault import write_vault


class Audit(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.root=Path(td.name); self.bundle=self.root/'bundle'
        self.s,self.paths,self.i,self.cx,self.cy,self.ev=fixture(self.bundle)
        self.g=project(self.s); self.a=analyse(self.s,self.g,self.paths)

    def partition(self,*groups,graph=None):
        graph=self.g if graph is None else graph
        result=copy.deepcopy(self.a); result['projection']=graph['parameters']
        parts=[sorted(self.i[k] for k in group) for group in groups]
        result['levels']=measurements(self.s,graph,self.paths,[sorted(parts)])
        return result

    def test_scope_oracle(self):
        i=self.i; ix=prepare(self.s,self.g,self.paths); m=scope(ix,[i['a'],i['c'],i['a']])
        self.assertEqual(m['source_lines'],4); self.assertEqual(m['external_source_lines'],6)
        self.assertEqual(m['internal_directed'],0)
        self.assertEqual(m['incoming_directed'],3); self.assertEqual(m['outgoing_directed'],3)
        self.assertEqual(set(m['bidirectional']),{i['b'],i['d']}); self.assertEqual(m['outgoing_only'],[i['g']]); self.assertFalse(m['incoming_only'])
        self.assertEqual(m['distinct_external_files'],3); self.assertEqual(m['undirected_cut'],4)
        self.assertEqual(m['dependencies']['outgoing']['evidence_count'],5)
        self.assertEqual(set(evidence_ids(ix,m['dependencies']['outgoing']['file_edges'])),{self.ev[k] for k in ('call1','call2','type','ref','cd')})
        self.assertEqual(m['boundary_concentration'],.5)
        self.assertEqual(m['cohesion'],0); self.assertEqual(m['conductance'],1)
        self.assertEqual(scope(ix,[])['source_lines'],0);self.assertIsNone(scope(ix,[])['conductance'])
        for c in self.a['levels'][-1]['communities']:
            self.assertEqual(scope(ix,c['members']),{k:c[k] for k in scope(ix,c['members'])})

    def test_labels(self):
        files={str(i):{'path':f'workspace/crates/alpha/src/f{i}.rs'} for i in range(10)}; ids=list(files)
        modules={i:{('alpha','bulk','stream',i)} for i in ids[:7]}; modules.update({i:{('alpha','secure',i)} for i in ids[7:]})
        self.assertEqual(display(ids,files,modules)['label'],'alpha · bulk / stream')
        modules={i:{('alpha','bulk' if int(i)<5 else 'secure',i)} for i in ids}
        self.assertEqual(display(ids,files,modules)['label'],'alpha · bulk + secure')
        modules={i:{('alpha' if int(i)<5 else 'beta','mod',i)} for i in ids}
        self.assertEqual(display(ids,files,modules)['label'],'alpha + beta')
        self.assertEqual(display(['1'],files,modules)['label'],'alpha · mod / 1')
        self.assertEqual(display(ids,files,{})['label_basis'],'source hierarchy')
        flat={'a':{'path':'workspace/snapshot.py'},'b':{'path':'workspace/evidence.py'},'c':{'path':'workspace/layout.py'},'d':{'path':'workspace/navigation.py'}}
        from naming import community_names, vocabulary
        mods={i:{('workspace',r['path'].split('/')[-1].split('.')[0])} for i,r in flat.items()}
        names=community_names([['a','b'],['c','d']],flat,mods,vocabulary(flat,mods))
        self.assertEqual(len({n['label'] for n in names}),2)
        self.assertTrue(all('Mixed modules' not in n['label'] and 'workspace' not in n['label'] for n in names))
        rows=[dict(id='c-'+digest([i]),label='Index' if i==0 else 'Alpha!') for i in range(4)]
        assign_tags(rows); self.assertEqual(len({r['tag'] for r in rows}),4); self.assertNotIn('index',{r['tag'] for r in rows})
        rev=copy.deepcopy(rows[::-1]); assign_tags(rev); self.assertEqual(rows,rev[::-1])
        self.assertEqual(community_id(ids),community_id(ids[::-1]))

    def test_seam_oracle_and_cycles(self):
        i=self.i; a=self.partition('ac','bdgo','e'); artifact=discover(self.s,self.paths,a,self.g,method='seams',order='boundary_directed')
        self.assertEqual(len(artifact['seams']),1); s=artifact['seams'][0]
        self.assertEqual(s['directed_count'],6); self.assertEqual(s['unordered_file_pairs'],4)
        self.assertEqual(len(s['reciprocal_file_pairs']),2); self.assertEqual(s['source_lines'],10)
        self.assertEqual(s['directional_imbalance'],0); self.assertEqual(s['boundary_concentration'],.5)
        self.assertEqual(len(s['cyclic_file_edges']),4); self.assertEqual(len(s['strong_components']),2)
        self.assertEqual({tuple(p) for p in s['file_edges']},{tuple(p) for q in a['levels'][0]['quotient'] for p in q['file_edges']})
        self.assertEqual(set(evidence_ids(prepare(self.s,self.g,self.paths),s['file_edges'])),{self.ev[k] for k in ('call1','call2','type','reverse','cross','cd','dc','ref')})
        self.assertEqual(len(artifact['topology']['quotient_cycle_components']),1)
        self.assertEqual(sum(c['cross_community'] for c in artifact['topology']['strong_components']),2)
        self.assertIn(sorted([i['b'],i['c']]),artifact['topology']['bridge_edges'])
        self.assertIn(i['b'],artifact['topology']['articulation_points'])
        # Contracted A->B and B->A without an actual directed cycle.
        g=copy.deepcopy(self.g); g['edges']=[e for e in g['edges'] if (e['source'],e['target']) in ((i['a'],i['b']),(i['d'],i['c']))]
        part=measurements(self.s,g,self.paths,[[sorted([i['a'],i['c']]),sorted([i['b'],i['d']])]])[0]
        t,_=topology(prepare(self.s,g,self.paths),part)
        self.assertEqual(len(t['quotient_cycle_components']),1); self.assertEqual(t['strong_components'],[])

    def test_budget_and_cross_lens(self):
        i=self.i; g=project(self.s,'behaviour',[self.cx]); a=analyse(self.s,g,self.paths)
        r=discover(self.s,self.paths,a,g,method='file',seed=i['a'],budget=2)['islands'][0]
        self.assertEqual(r['members'],[i['a']]); self.assertEqual(r['budget_status'],'within')
        self.assertEqual(r['measurement']['source_lines'],2); self.assertEqual(r['discovery']['distinct_external_files'],1)
        self.assertEqual(r['measurement']['distinct_external_files'],2)
        self.assertEqual(r['measurement']['outgoing_only'],[i['g']]); self.assertEqual(r['measurement']['bidirectional'],[i['b']])
        self.assertEqual(r['origins'][0]['omitted_candidates'],[i['b']])
        self.assertEqual(r['measurement']['dependencies']['outgoing']['evidence_count'],3)
        for seed in 'ef':
            r=discover(self.s,self.paths,a,g,method='file',seed=i[seed],budget=1)['islands'][0]
            self.assertEqual(r['members'],[i[seed]]); self.assertEqual(r['budget_status'],'exceeded')
        paths=dict(self.paths);del paths[i['a']]
        r=discover(self.s,paths,a,g,method='file',seed=i['a'],budget=10)['islands'][0]
        self.assertEqual(r['budget_status'],'unknown');self.assertEqual(r['members'],[i['a']])
        # Referenced-only destination may still be an explicit seed.
        r=discover(self.s,self.paths,self.a,self.g,method='file',seed=i['g'],budget=4)['islands'][0]
        self.assertIn(i['g'],r['members']);self.assertEqual(r['measurement']['source_lines'],4)

    def test_seam_islands_partial_and_secondary(self):
        i=self.i; a=self.partition('ac','bdgo','e'); seam=discover(self.s,self.paths,a,self.g,method='seams',order='boundary_directed')['seams'][0]
        r=discover(self.s,self.paths,a,self.g,method='seam',seed=seam['id'],budget=4)
        self.assertEqual(len(r['islands']),4)
        for island in r['islands']:
            self.assertEqual(island['budget_status'],'within'); self.assertEqual(len(island['members']),2)
            self.assertEqual(set(island['origins'][0]['seeds']),set(island['members']))
            self.assertTrue(set(island['members'])&set(seam['side_a'])); self.assertTrue(set(island['members'])&set(seam['side_b']))
            self.assertEqual(island['origins'][0]['omitted_seam_file_edges'],[p for p in seam['file_edges'] if not set(p)<=set(island['members'])])
        self.assertEqual(len({r['id'] for r in r['islands']}),4)
        r=discover(self.s,self.paths,a,self.g,method='seam',seed=seam['id'],budget=1)
        self.assertTrue(all(x['budget_status']=='exceeded' for x in r['islands']))
        r=discover(self.s,self.paths,a,self.g,method='seams',measurement_lens='behaviour',order='files')
        self.assertEqual(r['seams'][0]['id'],seam['id']);self.assertEqual(r['seams'][0]['measurement']['directed_count'],3)
        self.assertEqual(r['seams'][0]['measurement']['contexts'],sorted([self.cx,self.cy]))

    def test_finer_partition_and_empty(self):
        i=self.i; a=self.partition('abgo','cd','e')
        groups=[sorted([i[k] for k in group]) for group in ('ab','g','o','cd','e')]
        a['levels']=measurements(self.s,self.g,self.paths,[sorted(groups)])+a['levels']
        r=discover(self.s,self.paths,a,self.g,budget=4)
        self.assertEqual({tuple(x['members']) for x in r['islands']},{tuple(g) for g in groups})
        self.assertTrue(all(x['budget_status']=='within' for x in r['islands']))
        validate_analysis(self.s,self.paths,a)
        for k in (0,1):
            r=discover(self.s,self.paths,a,self.g,level=k)
            self.assertEqual(sum(s['directed_count'] for s in r['seams']),sum(q['directed_count'] for q in a['levels'][k]['quotient']))
        g=project(self.s,contexts=[]); a=analyse(self.s,g,self.paths); r=discover(self.s,self.paths,a,g)
        self.assertEqual(r['seams'],[]);self.assertEqual(r['islands'],[])

    def test_artifact_reproduction_and_rejection(self):
        a=self.a; r=discover(self.s,self.paths,a,self.g,budget=4)
        shuffled=copy.deepcopy(self.s); rng=random.Random(27)
        for k in ('files','relationships','modules','contexts','file_coverage'):rng.shuffle(shuffled[k])
        g=project(shuffled); b=analyse(shuffled,g,self.paths)
        self.assertEqual(r,discover(shuffled,self.paths,b,g,budget=4))
        validate_audit(self.s,self.paths,a,self.g,r)
        for key,value in [('level',99),('snapshot_fingerprint','bad'),('analysis_id','bad'),('measurement_projection',{})]:
            altered=copy.deepcopy(r);altered[key]=value
            with self.assertRaises(MapError):validate_audit(self.s,self.paths,a,self.g,altered)
        altered=copy.deepcopy(r);altered['islands'][0]['measurement']['source_lines']+=1
        with self.assertRaises(MapError):validate_audit(self.s,self.paths,a,self.g,altered)

    def test_cli_vault_utf8_and_hash_seeds(self):
        i=self.i; data='한글\r\nfn f() {}\n'.encode(); self.paths[i['a']].write_bytes(data)
        f=next(f for f in self.s['files'] if f['id']==i['a']);f.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        r=next(r for r in self.s['relationships'] if r['id']==self.ev['call1']);r['site']['bytes']=[8,10];r['id']=digest({k:v for k,v in r.items() if k!='id'})
        verify_snapshot(self.s);write_json(self.bundle/'snapshot.json',self.s)
        def cli(*args,seed='12',ok=True):
            result=subprocess.run([sys.executable,str(CLI),*map(str,args)],capture_output=True,text=True,env=dict(os.environ,PYTHONHASHSEED=seed))
            self.assertEqual(result.returncode==0,ok,result.stdout+result.stderr);return result
        ap=self.root/'a.json'; bp=self.root/'b.json'; out=self.root/'vault'
        for path,seed in ((ap,'13'),(bp,'91')):
            cli('audit',self.bundle,'--seed-file','alpha/a.rs','--max-lines','4','--output',path,seed=seed)
        self.assertEqual(ap.read_bytes(),bp.read_bytes()); artifact=json.loads(ap.read_text())
        cli('verify',self.bundle,'--audit',ap);cli('export',self.bundle,'--audit',ap,'--output',out)
        cli('export',self.bundle,'--audit',ap,'--level','99','--output',self.root/'bad',ok=False)
        self.assertEqual(json.loads((out/'audit.json').read_text()),artifact)
        graph=json.loads((out/'dependencies.json').read_text()); notes=graph['notes']
        self.assertIn('call(2) L1,2', (out/notes[i['b']]).read_text())
        self.assertIn('alpha/a.rs::a@',(out/notes[i['b']]).read_text());self.assertIn('→ alpha/b.rs::b@',(out/notes[i['b']]).read_text())
        self.assertTrue(any(k[:12] in (out/notes[i['b']]).read_text() for k in (r['id'],self.ev['call2'])))
        self.assertIn(data,(out/notes[i['a']]).read_bytes())
        targets={p.relative_to(out).as_posix().removesuffix('.md') for p in out.rglob('*.md')}
        for p in out.rglob('*.md'):
            for target in re.findall(r'\[\[([^|\]]+)(?:\|[^\]]*)?\]\]',p.read_text().split('\n## Source\n')[0]):self.assertIn(target,targets)
        for fid,path in notes.items():
            expected={notes[e['target']].removesuffix('.md') for e in graph['edges'] if fid == e['source']}
            header=(out/path).read_text().split('\n## Source\n')[0]
            actual={v for v in re.findall(r'\[\[([^|\]]+)\|',header) if v.startswith('files/')};self.assertEqual(actual,expected)
        self.assertEqual(json.loads((out/'.obsidian/graph.json').read_text())['search'],'path:files/')
        self.assertIn('gordian/island/',(out/notes[i['a']]).read_text())
        # Derived output tampering is rejected before export publication.
        artifact['islands'][0]['budget_status']='corrupt';write_json(ap,artifact)
        cli('verify',self.bundle,'--audit',ap,ok=False)
        cli('export',self.bundle,'--audit',ap,'--output',self.root/'corrupt',ok=False)
        self.assertFalse((self.root/'corrupt').exists())


if __name__=='__main__': unittest.main()
