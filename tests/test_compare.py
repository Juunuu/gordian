"""Independent historical oracles; deliberately synthetic, no HIR claims."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_analysis import fixture, CLI
from snapshot import digest, verify_snapshot, write_json
from compare import compare, briefing, overlap
from graph import project
from analysis import analyse
from audit import discover


def rekey(s, table, old, **changes):
    """Change one canonical record and propagate exact references through the fixture."""
    row=next(r for r in s[table] if r['id']==old)
    row.update(changes)
    new=digest(row['path'] if table=='files' else {k:v for k,v in row.items() if k!='id'})
    def replace(v):
        if isinstance(v,dict):return {k:replace(x) for k,x in v.items()}
        if isinstance(v,list):return [replace(x) for x in v]
        return new if v==old else v
    updated=replace(s);s.clear();s.update(updated)
    # Rehash downstream records until all references settle; fixture is acyclic.
    while True:
        pending=next(((t,r) for t in ('contexts','modules','entities','relationships') for r in s[t] if digest({k:v for k,v in r.items() if k!='id'})!=r['id']),None)
        if pending is None:break
        t,r=pending; rekey(s,t,r['id']);break
    return new


class Comparison(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.root=Path(td.name)
        self.a,self.ap,self.ids,self.cx,self.cy,self.ev=fixture(self.root/'a')
        self.a['selection']={'target':'fixture-target','toolchain':'fixture-toolchain','all_targets':True}
        self.b=copy.deepcopy(self.a); self.bp={}
        (self.root/'b'/'sources').mkdir(parents=True)
        for i,p in self.ap.items():
            self.bp[i]=self.root/'b'/'sources'/i;self.bp[i].write_bytes(p.read_bytes())
    def result(self,**kw):
        verify_snapshot(self.a);verify_snapshot(self.b)
        return compare((self.a,self.ap),(self.b,self.bp),**kw)
    def drop(self,*names):
        gone={self.ev[n] for n in names};self.b['relationships']=[r for r in self.b['relationships'] if r['id'] not in gone]
    def bundles(self):
        write_json(self.root/'a'/'snapshot.json',self.a);write_json(self.root/'b'/'snapshot.json',self.b)
    def test_identical_and_scope(self):
        r=self.result(files=['a.rs']);self.assertEqual(r['compatibility']['status'],'equivalent-observed-configuration')
        self.assertEqual(r['measurements']['before'],r['measurements']['after']);self.assertEqual(len(r['dependencies']),3)
        self.assertTrue(all(p['status']=='retained' for p in r['dependencies']))
        self.assertFalse(r['entity_changes']['changed_groups'])
    def test_pair_composition_and_direction(self):
        self.drop('call1','reverse');r=self.result(lens='behaviour')
        by={tuple((p['before'] or p['after'])['files']):p for p in r['dependencies']}
        a,b=self.ids['a'],self.ids['b'];self.assertEqual(by[a,b]['status'],'composition-changed')
        self.assertEqual(by[b,a]['status'],'observed-removal');self.assertEqual(by[a,b]['after']['composition'],{'call':1})
        self.assertEqual(r['measurements']['before']['internal_directed']-r['measurements']['after']['internal_directed'],1)
    def test_added_direction_and_incoming(self):
        r=next(r for r in self.b['relationships'] if r['id']==self.ev['cross']);fields={k:v for k,v in r.items() if k!='id'}
        # c -> b via entities that already exist in the fixture.
        fields.update(owner=r['target'],target=r['owner'],context=self.cy,from_file=self.ids['c'],to_file=self.ids['b'],site={'file':self.ids['c'],'bytes':[3,4]})
        self.b['relationships'].append(dict(id=digest(fields),**fields));res=self.result(files=['b.rs'])
        self.assertEqual(res['scope_inventory_counts'],{'unchanged':1});self.assertEqual(sum(p['status']=='observed-addition' for p in res['dependencies']),1)
    def test_context_config_exclusion(self):
        new=rekey(self.b,'contexts',self.cx,configuration={'feature':'new'});r=self.result()
        self.assertEqual(r['compatibility']['status'],'partial');self.assertEqual(r['compared_projection'][0]['contexts'],[self.cy]);self.assertIn(new,r['compatibility']['excluded_after'])
        self.assertFalse(any(p['status']!='retained' for p in r['dependencies']))
    def test_context_dependency_change(self):
        new=rekey(self.b,'contexts',self.cx,deps=[['beta',self.cy]]);r=self.result()
        self.assertIn(new,r['compared_projection'][1]['contexts']);self.assertTrue(any(p['dependency_changed'] for p in r['context_correspondence']['pairs']))
        self.assertTrue(all(p['status']=='retained' for p in r['dependencies']))
    def test_target_incompatible(self):
        self.b['producers']['fixture']['compatibility']['engine']='other';r=self.result();self.assertEqual(r['compatibility']['status'],'incompatible');self.assertEqual(r['dependencies'],[]);self.assertNotIn('internal_directed',r['measurements']['after'])
    def test_coverage_degrades(self):
        self.drop('reverse');self.b['diagnostics']['parse_diagnostic']=1;r=self.result()
        self.assertTrue(r['compatibility']['coverage_warning']);self.assertIn('no-longer-observed',[p['status'] for p in r['dependencies']])
    def test_coverage_count_change_qualifies_rediscovery(self):
        self.drop('reverse')
        self.b['coverage']['resolution_unresolved'] = 1
        g = project(self.a, 'behaviour')
        baseline = analyse(self.a, g, self.ap)
        result = self.result(before_analysis=baseline, rediscover=True)
        self.assertTrue(result['community_evolution']['coverage_warning'])
        self.assertIn('no-longer-observed', [p['status'] for p in result['dependencies']])
        self.b['status'] = 'degraded_static'
        result = self.result(before_analysis=baseline, rediscover=True)
        self.assertIsNone(result['community_evolution'])
        self.assertIn('rediscovery_limitation', result)

    def test_unresolved_observations_qualify_only_matching_origins(self):
        self.a['coverage']['resolution_unresolved'] = 1
        self.b['coverage']['resolution_unresolved'] = 2
        rekey(self.b, 'relationships', self.ev['reverse'],
              target=None, to_file=None, resolution='unresolved')
        self.drop('cd')
        for count in (2, 1):
            if count == 1:
                self.drop('unresolved')
                self.b['coverage']['resolution_unresolved'] = count
            result = self.result(lens='behaviour')
            self.assertFalse(result['compatibility']['global_coverage_warning'])
            rows = {tuple((p['before'] or p['after'])['files']): p for p in result['dependencies']}
            uncertain = rows[self.ids['b'], self.ids['a']]
            unrelated = rows[self.ids['c'], self.ids['d']]
            self.assertEqual(uncertain['status'], 'no-longer-observed')
            self.assertEqual(unrelated['status'], 'observed-removal')
        unknown = next(r for r in self.b['relationships'] if r['resolution'] == 'unresolved')
        rekey(self.b, 'relationships', unknown['id'], site=None, context=None,
              from_file=None, owner=None)
        result = self.result(lens='behaviour')
        self.assertTrue(result['compatibility']['global_coverage_warning'])

    def test_retained_pairs_reference_each_projection(self):
        result = self.result()
        for snapshot, side, params in zip((self.a, self.b), ('before', 'after'), result['compared_projection']):
            projected = {(edge['source'], edge['target']) for edge in project(snapshot, **params)['edges']}
            retained = {tuple(row[side]['files']) for row in result['dependencies']}
            self.assertEqual(projected, retained)
            self.assertTrue(all(set(row[side]) == {'files'} for row in result['dependencies']))

    def test_span_shift(self):
        old=next(r for r in self.b['entities'] if r['source']['file']==self.ids['a'] and r['context']==self.cx)
        rekey(self.b,'entities',old['id'],source={'file':self.ids['a'],'bytes':[2,3]});r=self.result()
        self.assertTrue(all(p['status']=='retained' for p in r['dependencies']));self.assertFalse(r['entity_changes']['changed_groups'])
    def test_exact_relocation(self):
        old=self.ids['b']; new=rekey(self.b,'files',old,path='workspace/alpha/renamed.rs');p=self.bp.pop(old);q=p.with_name(new);p.rename(q);self.bp[new]=q
        r=self.result(files=['b.rs']);self.assertEqual(r['scope']['after'],[new]);self.assertEqual(r['scope_inventory_counts'],{'relocation-candidate':1});self.assertTrue(all(p['status']=='retained' for p in r['dependencies']))
    def test_ambiguous_relocation(self):
        for name in ('e','f'):
            old=self.ids[name];new=rekey(self.b,'files',old,path=f'workspace/other/{name}.rs');p=self.bp.pop(old);q=p.with_name(new);p.rename(q);self.bp[new]=q
        r=self.result();self.assertEqual(len(r['file_ambiguities']),1);self.assertEqual(r['scope_inventory_counts']['ambiguous'],4)
    def test_unavailable(self):
        i=self.ids['f'];f=next(f for f in self.b['files'] if f['id']==i);f.update(available=False,sha256=None,bytes=None);self.bp.pop(i)
        r=self.result(files=['f.rs']);self.assertEqual(r['scope_inventory_counts'],{'unknown-content':1});self.assertEqual(r['measurements']['after']['unavailable_source_files'],1);self.assertIsNone(r['measurements']['after']['cohesion'])
    def test_overlap_split_merge(self):
        a=[dict(id='a',members=['1','2']),dict(id='b',members=['3'])];b=[dict(id='x',members=['1']),dict(id='y',members=['2','3'])]
        r=overlap(a,b,{i:i for i in '123'});self.assertEqual(len(r['overlaps']),3);self.assertEqual(sum(p['split'] for p in r['overlaps']),2);self.assertEqual(sum(p['merge'] for p in r['overlaps']),2)
    def test_analysis_seam_island_and_rediscovery(self):
        g=project(self.a,'behaviour');an=analyse(self.a,g,self.ap);au=discover(self.a,self.ap,an,g,method='file',seed=self.ids['a'],budget=4)
        r=self.result(before_analysis=an,before_audit=au,island=au['islands'][0]['id'],rediscover=True)
        self.assertEqual(r['scope']['before'],au['islands'][0]['members']);self.assertEqual(r['evolving_islands']['status'],'rediscovered');self.assertEqual(r['community_evolution']['status'],'overlap-not-architectural-proof')
        self.assertIn('enrichment',r)
        self.assertEqual(r['scope']['level'], au['level'])
        if au['seams']:
            r=self.result(before_analysis=an,before_audit=au,seam=au['seams'][0]['id']);self.assertEqual(r['seam_evolution']['before'],r['seam_evolution']['after'])
    def test_wrong_artifact(self):
        from common import MapError
        an=analyse(self.a,project(self.a),self.ap);self.drop('reverse')
        with self.assertRaises(MapError):self.result(before_analysis=an,after_analysis=an)
    def test_budget_cli_and_vault(self):
        self.drop('reverse');self.bundles();r=self.result(files=['a.rs']);before=(self.a,self.ap);after=(self.b,self.bp)
        for fmt in ('markdown','json'):
            data=briefing(r,before,after,format=fmt,budget=2048);self.assertLessEqual(len(data),2048)
            if fmt=='json':self.assertEqual(json.loads(data)['summary']['presented_pairs'],1)
        from common import MapError
        with self.assertRaises(MapError):briefing(r,before,after,budget=12)
        cmd=[str(CLI),'compare',str(self.root/'a'),str(self.root/'b')]
        out=self.root/'complete.json';vault=self.root/'vault'
        subprocess.run(cmd+['--detail','complete','--output',str(out),'--vault',str(vault)],check=True,capture_output=True)
        artifact=json.loads(out.read_bytes());self.assertEqual(artifact['comparison_id'],digest({k:v for k,v in artifact.items() if k!='comparison_id'}))
        self.assertTrue((vault/'History.md').exists());self.assertEqual(len(list((vault/'files').rglob('*.md'))),8)
        plain=self.root/'plain';subprocess.run([str(CLI),'export',str(self.root/'b'),'--output',str(plain)],check=True,capture_output=True)
        projection = json.loads((vault/'dependencies.json').read_bytes())
        self.assertEqual(projection['snapshot_fingerprint'], artifact['after_snapshot'])
        self.assertEqual(projection['parameters'], artifact['compared_projection'][1])
        self.assertEqual(json.loads((plain/'dependencies.json').read_bytes())['edges'], projection['edges'])
    def test_deterministic_and_evidence(self):
        self.drop('reverse');self.bundles();cmd=[str(CLI),'compare',str(self.root/'a'),str(self.root/'b'),'--detail','evidence','--format','json']
        outputs=[subprocess.check_output(cmd,env=os.environ|{'PYTHONHASHSEED':str(i)}) for i in (2,7)]
        self.assertEqual(*outputs);s=json.loads(outputs[0])['summary'];self.assertEqual(s['matched_records'],1);self.assertEqual(s['presented_records'],1);self.assertEqual(s['detailed_records'],1)
    def test_modified_source_and_outside_scope(self):
        for name,data in [('a',b'// longer\nfn f() {}\n// third\n'),('f',b'// more\n// lines\nfn f() {}\n// fourth\n')]:
            i=self.ids[name];self.bp[i].write_bytes(data);f=next(f for f in self.b['files'] if f['id']==i);f.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        r=self.result(files=['a.rs']);self.assertEqual(r['scope_inventory_counts'],{'modified':1});self.assertEqual(r['measurement_deltas']['measurements']['source_lines']['absolute'],1);self.assertEqual(r['measurement_deltas']['outside_scope']['source_lines']['absolute'],2)
    def test_removed_seed(self):
        g=project(self.a,'behaviour');an=analyse(self.a,g,self.ap);au=discover(self.a,self.ap,an,g,method='file',seed=self.ids['e'],budget=4)
        i=self.ids['e'];self.b['files']=[f for f in self.b['files'] if f['id']!=i];self.b['entities']=[e for e in self.b['entities'] if e['source']['file']!=i];self.b['modules']=[m for m in self.b['modules'] if m['source']['file']!=i];self.bp.pop(i)
        r=self.result(before_analysis=an,before_audit=au,island=au['islands'][0]['id'],rediscover=True)
        self.assertEqual(r['scope']['after'],[]);self.assertEqual(r['evolving_islands']['status'],'not-rediscovered');self.assertEqual(r['scope_inventory_counts'],{'removed':1})
    def test_reordered_tables_and_test_capture(self):
        r=self.result();
        for table in ('contexts','modules','entities','files','relationships','file_coverage'):self.b[table].reverse()
        self.assertEqual(self.result(),r)
        self.b['selection']['all_targets']=False;new=self.result();self.assertEqual(new['compatibility']['status'],'partial');self.assertEqual(new['compatibility']['selection_changes']['all_targets'],[True,False])
    def test_schema_and_no_networkx(self):
        self.bundles();script='import sys,runpy;sys.modules["networkx"]=None;sys.argv='+repr([str(CLI),'compare',str(self.root/'a'),str(self.root/'b')])+';runpy.run_path('+repr(str(CLI))+',run_name="__main__")'
        import sys
        subprocess.run([sys.executable,'-c',script],check=True,capture_output=True)
        self.b['schema']=2;self.bundles();p=subprocess.run([str(CLI),'compare',str(self.root/'a'),str(self.root/'b')],capture_output=True);self.assertNotEqual(p.returncode,0);self.assertIn(b'Unsupported snapshot schema',p.stderr)
