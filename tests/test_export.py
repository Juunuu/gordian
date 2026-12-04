"""Independent portable export oracles. These are not native HIR tests."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from test_analysis import fixture, CLI
from snapshot import write_json, fingerprint
from graph import project
from analysis import analyse, measurements
from audit import discover
from export import Package, PAGE


def read(path): return json.loads(path.read_bytes())


def checked_catalog(root):
    manifest=read(root/'manifest.json'); raw=(root/'catalog.json').read_bytes()
    assert manifest['catalog']==dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    catalog=json.loads(raw)
    for name,e in catalog['entries'].items():
        data=(root/name).read_bytes(); assert e==dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()), name
    return catalog


def table(root, descriptor, name):
    rows={}
    for b in descriptor['tables'][name]:
        chunk=read(root/b['path']); assert len(chunk)==b['count'] and chunk[0]['key']==b['first'] and chunk[-1]['key']==b['last']
        for row in chunk:
            assert row['key'] not in rows;rows[row['key']]=row['value']
    return rows


class ObservatoryExport(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.bundle=self.root/'snapshot'; self.s,self.paths,self.ids,self.cx,self.cy,self.ev=fixture(self.bundle)
        self.s['selection']={'target':'fixture','toolchain':'fixture','all_targets':True};write_json(self.bundle/'snapshot.json',self.s)
    def cli(self,*args,**kw):return subprocess.run([str(CLI),*map(str,args)],capture_output=True,check=True,**kw)
    def test_current_and_determinism(self):
        g=project(self.s,'behaviour');a=analyse(self.s,g,self.paths);u=discover(self.s,self.paths,a,g,budget=8)
        ap=self.root/'analysis.json';up=self.root/'audit.json';write_json(ap,a);write_json(up,u)
        dirs=[self.root/'v1',self.root/'v2']
        for seed,v in enumerate(dirs):self.cli('export',self.bundle,'--analysis',ap,'--audit',up,'--output',v,'--observatory',env=os.environ|{'PYTHONHASHSEED':str(seed+2)})
        root=dirs[0]/'gordian';c=checked_catalog(root);d=c['observations']['after'];o=read(root/d['overview']);self.assertEqual(o['snapshot_fingerprint'],fingerprint(self.s));self.assertEqual(o['projection'],g['parameters']);self.assertEqual(o['level'],u['level']);self.assertEqual(len(o['scopes']),len(u['seams'])+len(u['islands']))
        communities=table(root,d,'communities')
        cycles=table(root,d,'cycles')
        expected_sccs={s['id'] for s in u['topology']['strong_components']}
        self.assertEqual({i for i,r in cycles.items() if r['kind']=='file-scc'},expected_sccs)
        pairs={(e['source'],e['target']) for e in g['edges']}
        for row in cycles.values():
            self.assertTrue({tuple(p) for p in row['file_edges']} <= pairs)
        for group in o['levels'][u['level']]:
            row=communities[group['key']]
            self.assertEqual(row['locality'],next(c['locality'] for c in a['levels'][u['level']]['communities'] if c['id']==group['id']))
            self.assertEqual(set(row['cycle_refs']),{i for i,r in cycles.items() if group['id'] in r['communities']})
        rows=table(root,d,'relationships');self.assertEqual(rows,{r['id']:r for r in self.s['relationships']})
        self.assertEqual(table(root,d,'entities'),{r['id']:r for r in self.s['entities']})
        idx=table(root,d,'lookup');self.assertEqual(len(o['pairs']),len(g['edges']))
        for e in g['edges']:
            key=f'pair:{e["source"]}:{e["target"]}:';ids=[i for k,v in sorted(idx.items()) if k.startswith(key) for i in v];self.assertEqual(ids,e['evidence'])
        for f in o['files']:
            self.assertTrue((dirs[0]/f['note']).is_file());self.assertEqual((root/f['source']).read_bytes(),self.paths[f['id']].read_bytes())
        self.assertEqual({str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}, {str(p.relative_to(dirs[1]/'gordian')):p.read_bytes() for p in (dirs[1]/'gordian').rglob('*') if p.is_file()})
        plain=self.root/'plain';self.cli('export',self.bundle,'--output',plain);self.assertFalse((plain/'gordian').exists())
    def test_quotient_cycle_preserves_overview_pairs(self):
        g=project(self.s)
        a=analyse(self.s,g,self.paths)
        # Force a deterministic fine partition with reciprocal cross-community
        # edges. The usual fixture's discovered partition hides this case.
        parts=[[i] for i,node in sorted(g['nodes'].items()) if node['status']!='inactive']
        a['levels']=measurements(self.s,g,self.paths,[parts])
        u=discover(self.s,self.paths,a,g,method='seams')
        self.assertTrue(u['topology']['quotient_cycle_components'])
        pkg=Package(self.root/'quotient')
        d=pkg.observation('after',(self.s,self.paths),g,a,0,u,{})
        o=read(pkg.root/d['overview'])
        expected=[dict(source=e['source'],target=e['target'],kinds=e['kinds'],
                       contexts=e['contexts'],count=len(e['evidence'])) for e in g['edges']]
        self.assertEqual(o['pairs'],expected)
        cycles=table(pkg.root,d,'cycles')
        quotient=[r for r in cycles.values() if r['kind']=='quotient-scc']
        self.assertEqual(len(quotient),len(u['topology']['quotient_cycle_components']))
        for row in quotient:
            members=set(row['communities'])
            self.assertEqual(row['file_edges'],sorted(p for q in a['levels'][0]['quotient']
                if q['source'] in members and q['target'] in members for p in q['file_edges']))

    def test_historical_fixed_and_qualified(self):
        import copy
        candidate=self.root/'candidate';candidate.mkdir();(candidate/'sources').mkdir();b=copy.deepcopy(self.s)
        for i,p in self.paths.items():(candidate/'sources'/i).write_bytes(p.read_bytes())
        b['relationships']=[r for r in b['relationships'] if r['id']!=self.ev['reverse']];b['diagnostics']['parse_diagnostic']=1;write_json(candidate/'snapshot.json',b)
        out=self.root/'history';complete=self.root/'fixed.json';self.cli('compare',self.bundle,candidate,'--file','a.rs','--lens','behaviour','--vault',out,'--observatory','--detail','complete','--output',complete)
        root=out/'gordian';c=checked_catalog(root);self.assertEqual(len(c['comparisons']),2);before,after=[read(root/c['observations'][s]['overview']) for s in ('before','after')];self.assertEqual(before['snapshot_fingerprint'],fingerprint(self.s));self.assertEqual(after['snapshot_fingerprint'],fingerprint(b));self.assertTrue(all(f['note'] is None for f in before['files']))
        comparison=read(root/c['comparisons'][1]['overview']);self.assertEqual(comparison['comparison_id'],read(complete)['comparison_id']);self.assertEqual(comparison['scope']['before'],[self.ids['a']]);self.assertIn('no-longer-observed',[r['status'] for r in comparison['dependencies']]);self.assertEqual(comparison['compared_projection'],[before['projection'],after['projection']]);self.assertEqual(read(out/'comparison.json')['scope']['kind'],'workspace')
    def test_block_boundaries_and_duplicate_order(self):
        from common import MapError
        pkg=Package(self.root/'blocks');rows=[(f'{i:06d}',{'data':'x'*1000}) for i in range(1200)];ranges=pkg.table('test',rows);self.assertGreater(len(ranges),4);self.assertEqual(table(pkg.root,{'tables':{'test':ranges}},'test'),dict(rows));self.assertTrue(all(b['count']<=256 for b in ranges));self.assertTrue(all((pkg.root/b['path']).stat().st_size<=256*1024 for b in ranges));
        with self.assertRaises(MapError):pkg.table('bad',[('a',{}),('a',{})])
    def test_stale_analysis_no_publication(self):
        a=analyse(self.s,project(self.s),self.paths);a['snapshot_fingerprint']='0'*64;path=self.root/'stale.json';write_json(path,a);out=self.root/'bad';p=subprocess.run([str(CLI),'export',str(self.bundle),'--analysis',str(path),'--output',str(out),'--observatory'],capture_output=True);self.assertNotEqual(p.returncode,0);self.assertFalse(out.exists())
