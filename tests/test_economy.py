"""P3.1 retrieval policy oracles; synthetic evidence, not native Rust extraction."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from test_analysis import fixture
from context import context, resolve, render, category
from evidence import Evidence
from graph import project
from analysis import analyse
from audit import discover, validate_audit
from naming import composition, island_display
from snapshot import digest, verify_snapshot, write_json
from common import MapError


def mixed_fixture(bundle):
    s,paths,ids,cx,cy,_=fixture(bundle)
    a=ids['a']; f=next(f for f in s['files'] if f['id']==a)
    data=b'// line\n'*160; paths[a].write_bytes(data)
    f.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
    def row(table,**fields):
        ident=digest(fields);s[table].append(dict(id=ident,**fields));return ident
    ext='sysroot/core/src/option.rs';ext_id=digest(ext)
    c=row('contexts',producer='fixture',label='Runtime',root='sysroot/core/src/lib.rs',package='runtime',member=False,anchor={'name':'runtime'},configuration={},deps=[])
    s['files'].append(dict(id=ext_id,path=ext,workspace=False,available=False,generated=False,language='rust',encoding='utf-8',scope='runtime',roles={},sha256=None,bytes=None,inventoried=False,active_contexts=[c],referenced=True))
    module=row('modules',context=c,path=['option'],source=dict(file=ext_id,bytes=[0,1]))
    target=row('entities',context=c,module=module,kind='enum',name='Option',qualified='Option',source=dict(file=ext_id,bytes=[0,1]))
    owner=next(e['id'] for e in s['entities'] if e['source']['file']==a and e['context']==cx)
    for n in range(100):
        row('relationships',kind='reference',facets=[],context=cx,owner=owner,target=target,site=dict(file=a,bytes=[n*8,n*8+1]),target_site=None,from_file=a,to_file=ext_id,resolution='resolved',evidence={})
    verify_snapshot(s);write_json(bundle/'snapshot.json',s)
    return s,paths,ids,cx,cy


class Economy(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup)
        self.bundle=Path(td.name)/'bundle';self.s,self.paths,self.ids,self.cx,self.cy=mixed_fixture(self.bundle)
        self.ev=Evidence(self.s,self.paths);self.q=resolve(self.ev,files=['a.rs'])

    def query(self,**kw):
        return json.loads(context(self.ev,self.q,{'lens':'behaviour'},format='json',**kw))

    def test_workspace_first_and_exact_filters(self):
        r=self.query(detail='evidence',budget=16384)
        self.assertEqual(r['metadata']['categories'],{'workspace':5,'internal':1,'external':1,'runtime':100,'other':1})
        self.assertEqual(r['metadata']['policy_deferred_records'],103)
        entries=r['entries'];pairs=[e for e in entries if e['type']=='dependency'];groups=[e for e in entries if e['type']=='evidence']
        self.assertEqual(len(pairs),3);self.assertEqual(sum(e['records'] for e in groups),5)
        self.assertTrue(all(e['category']=='workspace' for e in groups))
        self.assertEqual([e['outside_discovery_selection'] for e in groups],sorted(e['outside_discovery_selection'] for e in groups))
        self.assertEqual(r['summary']['matched_records'],108)
        self.assertEqual(r['summary']['presented_records'],108)
        self.assertEqual(r['summary']['detailed_records'],5)
        self.assertEqual(r['summary']['aggregated_records'],103)
        sysroot=self.query(detail='evidence',evidence_scope='runtime',budget=8192)
        self.assertEqual(sysroot['summary']['matched_records'],100)
        self.assertEqual(sysroot['summary']['detailed_records'],100)
        self.assertEqual(sysroot['metadata']['workspace_pairs'],dict(incoming=0,outgoing=0,internal=0))
        allrows=self.query(detail='complete',budget=None)
        self.assertEqual(len([e for e in allrows['entries'] if e['type']=='canonical']),108)
        filtered=self.query(detail='complete',evidence_scope='internal',budget=None)
        self.assertEqual(filtered['summary']['matched_records'],1)
        self.assertEqual(filtered['summary']['detailed_records'],1)

    def test_markdown_small_budget_and_discovery(self):
        text=context(self.ev,self.q,{'lens':'behaviour'},budget=2048)
        self.assertLessEqual(len(text),2048);self.assertNotIn(b'sysroot/core/src/option.rs',text)
        report=json.loads(text.decode().split('Summary: ')[-1]);self.assertEqual(report['presented_pairs'],3)
        self.assertEqual(report['omitted_pairs'],0)
        self.assertEqual(report['detailed_records'],0)
        self.assertIn(b'workspace 5',text);self.assertIn(b'runtime 100',text)
        for budget in (1024,2048,4096):
            try:out=context(self.ev,self.q,{'lens':'behaviour'},detail='evidence',budget=budget)
            except MapError:continue
            self.assertLessEqual(len(out),budget)
            summary=json.loads(out.decode().split('Summary: ')[-1]);self.assertEqual(summary['presented_records'],summary['detailed_records']+summary['aggregated_records']);self.assertEqual(summary['presented_records']+summary['omitted_records'],108)

    def test_exact_symbol_keeps_nonworkspace(self):
        owner=next(e for e in self.s['entities'] if e['source']['file']==self.ids['a'] and e['context']==self.cx)
        q=resolve(self.ev,symbol=owner['id'])
        r=json.loads(context(self.ev,q,{},detail='evidence',format='json',budget=16384))
        self.assertEqual(r['summary']['matched_records'],107);self.assertEqual(r['summary']['detailed_records'],107)
        self.assertTrue(any(e.get('category')=='runtime' for e in r['entries']))
        self.assertEqual(r['metadata']['policy_deferred_records'],0)

    def test_island_inventory_and_naming(self):
        g=project(self.s,'behaviour');a=analyse(self.s,g,self.paths)
        audit=discover(self.s,self.paths,a,g,method='file',seed=self.ids['b'],budget=4)
        island=audit['islands'][0];self.assertIn('seed',island['label']);self.assertIn('b',island['label'])
        self.assertEqual(island['id'],'i-'+digest(island['members']));self.assertEqual(audit['schema'],3)
        q=resolve(self.ev,island=island['id'],analysis=a,audit=audit)
        r=json.loads(context(self.ev,q,g['parameters'],analysis=a,audit=audit,format='json',budget=16384))
        types=[e['type'] for e in r['entries']];self.assertEqual(types[0],'origin')
        self.assertEqual(r['summary']['presented_members'],len(island['members']))
        if 'dependency' in types:self.assertLess(max(i for i,t in enumerate(types) if t=='file'),types.index('dependency'))
        complete=json.loads(context(self.ev,q,g['parameters'],analysis=a,audit=audit,format='json',detail='complete',budget=None))
        self.assertEqual(complete['metadata']['island_origins'],island['origins'])
        validate_audit(self.s,self.paths,a,g,audit)
        old=dict(audit,schema=2)
        with self.assertRaises(MapError):validate_audit(self.s,self.paths,a,g,old)

    def test_nonexclusive_composition(self):
        comp=composition({'a','b','c'},{'a':{('alpha','m'),('beta','n')},'b':{('alpha','m')}})
        self.assertEqual(comp,dict(packages={'alpha':2,'beta':1},modules={'alpha::m':2,'beta::n':1},unknown=1))


if __name__=='__main__':unittest.main()
