"""Independent P3 oracles over portable canonical fixture records."""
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
from evidence import Evidence
from context import context, resolve, render, source_entries
from graph import project
from measure import prepare, scope, evidence_ids
from analysis import analyse, validate_analysis
from audit import discover
from roles import classify
from snapshot import digest, verify_snapshot, write_json
from vault import write_vault


class Context(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        self.root=Path(td.name); self.bundle=self.root/'bundle'
        self.s,self.paths,self.i,self.cx,self.cy,self.ids=fixture(self.bundle)

    def ev(self): return Evidence(self.s,self.paths)

    def query(self,*,file='a.rs',symbol=None,discovery=None,**kw):
        e=self.ev(); q=resolve(e,files=[file] if file else [],symbol=symbol)
        return json.loads(context(e,q,discovery or {},format='json',**kw))

    def cli(self,*args,ok=True,seed='13',site=True):
        r=subprocess.run([sys.executable,*([] if site else ['-S']),str(CLI),'context',str(self.bundle),*map(str,args)],capture_output=True,env=dict(os.environ,PYTHONHASHSEED=seed))
        self.assertEqual(r.returncode==0,ok,r.stderr.decode());return r

    def test_change_scenarios(self):
        def candidates(result):
            return {r['path']:r['roles'] for r in result['entries'] if r['type']=='change_candidate'}
        impl=candidates(self.query(file='b.rs',change='implementation',budget=16384))
        interface=candidates(self.query(file='b.rs',change='interface',budget=16384))
        self.assertEqual(impl, {'alpha/a.rs':{'dependency_contract':1},'beta/c.rs':{'dependency_contract':1}})
        self.assertEqual(interface['alpha/o.rs'],{'potential_consumer':1})
        self.assertEqual(interface['alpha/a.rs'],{'dependency_contract':1,'potential_consumer':1})
        contract=candidates(self.query(file='c.rs',change='contract',budget=16384))
        self.assertEqual(contract['alpha/b.rs'],{'potential_consumer':1})
        self.assertEqual(contract['alpha/a.rs'],{'potential_consumer':2})
        self.assertEqual(contract['alpha/o.rs'],{'potential_consumer':2})
        e=self.ev()
        symbol=next(x for x in e.entities.values() if x['name']=='b' and x['context']==self.cy)
        exact=candidates(self.query(file=None,symbol=symbol['id'],change='interface',budget=16384))
        self.assertEqual(exact, {'alpha/a.rs':{'potential_consumer':1}})

    def test_file_scope_and_measurement_agreement(self):
        result=self.query(); m=result['metadata']; count=result['summary']
        self.assertEqual(m['record_directions'],{'incoming':1,'outgoing':6,'internal':1})
        self.assertEqual(count['matched_records'],8);self.assertEqual(count['presented_records'],8)
        self.assertEqual(count['source_lines'],0)
        a=scope(prepare(self.s,project(self.s),self.paths),[self.i['a']])
        self.assertEqual(m['workspace_pairs'],{'incoming':a['incoming_directed'],'outgoing':a['outgoing_directed'],'internal':a['internal_directed']})
        self.assertEqual(m['outside_discovery_graph_records'],3) # local, external, unresolved
        self.assertEqual(m['coverage']['considered'],10)
        self.assertFalse(any(x['type']=='source' for x in result['entries']))
        e=self.ev();q=resolve(e,files=['a.rs','beta/c.rs']); r=json.loads(context(e,q,{},format='json',budget=8192))
        self.assertEqual(r['metadata']['primary_count'],2)
        self.assertEqual(r['summary']['matched_records'],11)

    def test_symbol_exact_and_ambiguity(self):
        e=self.ev(); symbol=next(x for x in e.entities.values() if x['name']=='a' and x['context']==self.cx)
        for name in ('a','a::a'):
            with self.assertRaises(MapError):resolve(e,files=['a.rs'],symbol=name)
        q=resolve(e,symbol=symbol['id']);r=json.loads(context(e,q,{},format='json',budget=8192,detail='evidence'))
        self.assertEqual(r['metadata']['symbol']['id'],symbol['id']);self.assertEqual(r['summary']['matched_records'],7)
        self.assertEqual(r['metadata']['record_directions'],{'incoming':1,'internal':1,'outgoing':5})
        rows=[v for v in r['entries'] if v['type']=='evidence'];self.assertTrue(any(x['records']==2 for x in rows))
        self.assertEqual(sum(x['records'] for x in rows),7)
        self.assertEqual(resolve(e,symbol=symbol['id'][:12])['entity'],symbol)
        with self.assertRaises(MapError):resolve(e,files=['a.rs','b.rs'],community='bad')
        with self.assertRaises(MapError):resolve(e,files=['missing.rs'])
        # Qualified names work when unambiguous; keep the true canonical ID.
        definition={k:v for k,v in symbol.items() if k!='id'};definition['name']='unique_symbol'
        definition['qualified']='a::unique_symbol'
        unique=dict(id=digest(definition),**definition);self.s['entities'].append(unique);verify_snapshot(self.s)
        self.assertEqual(resolve(self.ev(),files=['a.rs'],symbol='a::unique_symbol')['entity'],unique)

    def test_cross_lens_and_context_selection(self):
        r=self.query(discovery={'lens':'behaviour','contexts':[self.cx]})
        self.assertEqual(r['metadata']['outside_discovery_selection_records'],1) # import
        self.assertEqual(r['summary']['matched_records'],7)
        self.assertEqual(r['metadata']['evidence']['contexts'],[self.cx])
        r=self.query(discovery={'lens':'behaviour','contexts':[self.cx]},contexts=[self.cy])
        self.assertEqual(r['summary']['matched_records'],1)
        self.assertEqual(r['metadata']['outside_discovery_selection_records'],1)
        self.assertEqual(r['metadata']['evidence']['contexts'],[self.cy])
        r=self.query(discovery={'lens':'behaviour','contexts':[self.cx]},kinds=['type'])
        self.assertEqual(r['summary']['matched_records'],0) # type originates in cy, not cx
        self.assertEqual(self.query(file='f.rs')['summary']['matched_records'],0)
        self.assertEqual(self.query(file='g.rs')['summary']['matched_records'],1)
        with self.assertRaises(MapError):self.query(contexts=['invalid'])

    def test_complete_and_stateless_filters(self):
        output=self.root/'complete.json';r=self.cli('--file','a.rs','--detail','complete','--output',output,site=False)
        self.assertEqual(r.stdout,b'')
        data=json.loads(output.read_bytes());records=[x['record'] for x in data['entries'] if x['type']=='canonical']
        expected=[x for x in self.s['relationships'] if self.i['a'] in (x['from_file'],x['to_file'])]
        self.assertEqual(records,sorted(expected,key=lambda x:x['id']))
        self.assertIsNone(data['metadata']['max_bytes'])
        self.assertEqual(data['summary']['omitted_records'],0)
        self.cli('--file','a.rs','--detail','complete',ok=False)
        self.cli('--file','a.rs','--detail','complete','--output',self.root/'bad','--max-bytes','2000',ok=False)
        filtered=self.cli('--file','a.rs','--related-file','b.rs','--evidence-kind','call','--format','json')
        self.assertEqual(json.loads(filtered.stdout)['summary']['matched_records'],2)
        filtered=self.cli('--file','a.rs','--evidence-id',self.ids['call1'][:12],'--format','json')
        self.assertEqual(json.loads(filtered.stdout)['summary']['matched_records'],1)

    def test_budget_actual_exact_and_determinism(self):
        rows=[(dict(type='symbol',name='한글',kind='const',ref='a',definition='a.rs:1',context='b'),1,True)]
        for fmt in ('markdown','json'):
            full=render({'value':'測試'},rows,1,format=fmt,budget=None)
            self.assertEqual(full,render({'value':'測試'},rows,1,format=fmt,budget=len(full)))
            with self.assertRaises(MapError):render({'value':'測試'},rows,1,format=fmt,budget=len(full)-1)
            for budget in (1,500,1800,2000,4096):
                r=subprocess.run([sys.executable,str(CLI),'context',str(self.bundle),'--file','a.rs','--detail','evidence','--format',fmt,'--max-bytes',str(budget)],capture_output=True)
                if r.returncode: self.assertEqual(r.stdout,b'');self.assertIn(b'budget',r.stderr)
                else:
                    self.assertLessEqual(len(r.stdout),budget);r.stdout.decode('utf-8')
                    if fmt=='json':
                        s=json.loads(r.stdout)['summary'];self.assertEqual(s['matched_records'],s['presented_records']+s['omitted_records'])
        self.assertEqual(self.cli('--file','a.rs',seed='13',site=False).stdout,self.cli('--file','a.rs',seed='99',site=False).stdout)
        e=self.ev();q=resolve(e,files=['a.rs']);a=context(e,q,{},detail='evidence')
        shuffled=copy.deepcopy(self.s);rng=random.Random(98)
        for t in ('files','entities','relationships','contexts','modules','file_coverage'):rng.shuffle(shuffled[t])
        e=Evidence(shuffled,self.paths);self.assertEqual(a,context(e,resolve(e,files=['a.rs']),{},detail='evidence'))
        # Tight optional output still has a complete footer and explicit omissions.
        r=self.query(budget=1900,detail='evidence');self.assertGreater(r['summary']['omitted_records'],0)

    def test_source_bytes_ranges_and_required_budget(self):
        data='한글\r\nfn f() {}\n'.encode();i=self.i['a'];self.paths[i].write_bytes(data)
        f=next(x for x in self.s['files'] if x['id']==i);f.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        e=self.ev();self.assertEqual(e.lines(dict(file=i,bytes=[8,10])),(2,2));self.assertEqual(e.loc(i),2)
        q=resolve(e,files=['a.rs']);raw=context(e,q,{},format='json',include_source=True,supporting=True,budget=16384)
        r=json.loads(raw);sources=[x for x in r['entries'] if x['type']=='source']
        primary=[x for x in sources if x['policy']=='primary'];self.assertEqual(len(primary),1)
        self.assertEqual(primary[0]['source'].encode(),data)
        ranges={}
        for x in sources:
            a,b=x['bytes'];p=x['path'];self.assertTrue(all(b<=c or a>=d for c,d in ranges.get(p,[])));ranges.setdefault(p,[]).append((a,b))
        with self.assertRaises(MapError):context(e,q,{},include_source=True,budget=100)
        # Exact valid span from a captured entity (fixture b is ASCII).
        b=next(x for x in e.entities.values() if x['name']=='b' and x['context']==self.cx)
        q=resolve(e,symbol=b['id']);r=json.loads(context(e,q,{},include_source=True,format='json',budget=8192))
        self.assertEqual(next(x['source'] for x in r['entries'] if x['type']=='source').encode(),self.paths[self.i['b']].read_bytes()[:1])
        # Primary cannot be silently shortened to fit.
        q=resolve(e,files=['a.rs']);self.paths[i].write_bytes(b'x'*9000);e=self.ev()
        with self.assertRaises(MapError):context(e,q,{},include_source=True,budget=4096)

    def test_architectural_scopes_and_artifact_validation(self):
        e=self.ev();g=project(self.s,'behaviour');a=analyse(self.s,g,self.paths);r=discover(self.s,self.paths,a,g,budget=4)
        p=a['levels'][-1];c=p['communities'][0];island=r['islands'][0]
        for kw in (dict(community=c['tag']),dict(island=island['id'])):
            q=resolve(e,analysis=a,audit=r,**kw);out=json.loads(context(e,q,g['parameters'],analysis=a,audit=r,format='json',budget=8192))
            self.assertEqual(out['metadata']['scope_id'],q['id']);self.assertEqual(out['metadata']['evidence']['lens'],'combined')
        if r['seams']:
            seam=r['seams'][0];q=resolve(e,analysis=a,audit=r,seam=seam['tag']);out=json.loads(context(e,q,g['parameters'],analysis=a,audit=r,format='json',budget=8192,detail='complete'))
            rows=[x['record'] for x in out['entries'] if x['type']=='canonical'];left,right=q['sides']
            self.assertTrue(all((x['from_file'] in left and x['to_file'] in right) or (x['from_file'] in right and x['to_file'] in left) for x in rows))
        ap=self.root/'analysis.json';rp=self.root/'audit.json';write_json(ap,a);write_json(rp,r)
        self.cli('--analysis',ap,'--community',c['tag'],site=False)
        self.cli('--analysis',ap,'--audit',rp,'--island',island['id'])
        self.cli('--analysis',ap,'--context',self.cx,'--file','a.rs',ok=False)
        a['schema']=2;write_json(ap,a);self.cli('--analysis',ap,'--file','a.rs',ok=False)

    def test_roles_and_directed_vault(self):
        e=self.ev();f=e.files[self.i['a']];self.assertEqual(classify(f,e.contexts),{'implementation':['captured-target']}) # both lib contexts, one cfg(test)
        def fake(path,roles=None):return dict(path=path,active_contexts=[],roles=roles or {})
        self.assertEqual(classify(fake('workspace/tests/integration.rs',{'integration-test':['captured-target']}),{}),{'integration-test':['captured-target']})
        self.assertEqual(classify(fake('workspace/tests/common/mod.rs',{'test-support':['captured-target']}),{}),{'test-support':['captured-target']})
        self.assertEqual(classify(fake('workspace/tests/inactive.rs'),{}),{'integration-test':['path-probable']})
        self.assertEqual(set(classify(fake('workspace/src/lib.rs',{'implementation':['captured-target'],'test-support':['captured-target']}),{})),{'implementation','test-support'})
        self.assertEqual(classify(fake('workspace/odd.rs'),{}),{'unknown':['insufficient-evidence']})
        # A verified import-only relationship makes e isolated in Behaviour, active in Combined.
        owner=next(x['id'] for x in e.entities.values() if x['name']=='e' and x['context']==self.cx)
        target=next(x['id'] for x in e.entities.values() if x['name']=='b' and x['context']==self.cx)
        row=dict(kind='import',facets=['api'],context=self.cx,owner=owner,target=target,site=dict(file=self.i['e'],bytes=[1,2]),target_site=None,from_file=self.i['e'],to_file=self.i['b'],resolution='resolved',evidence={})
        self.s['relationships'].append(dict(id=digest(row),**row));verify_snapshot(self.s)
        g=project(self.s,'behaviour');self.assertEqual(g['nodes'][self.i['e']]['status'],'isolated')
        a=analyse(self.s,g,self.paths);out=self.root/'vault';notes=write_vault(out,self.s,g,self.paths,a)
        text=(out/notes[self.i['e']]).read_text();self.assertIn('Additional Combined evidence',text);self.assertIn('import',text)
        self.assertNotIn('[[files/',text.split('\n## Source\n')[0]);self.assertIn('gordian/status/isolated',text)
        # Community-to-community links equal the actual directed quotient, not reverse navigation.
        part=a['levels'][-1];tags={c['id']:c['tag'] for c in part['communities']}
        for c in part['communities']:
            text=(out/'communities'/(c['tag']+'.md')).read_text()
            actual=set(re.findall(r'\[\[communities/([^|\]]+)\|',text))-{'Index'}
            expected={tags[q['target']] for q in part['quotient'] if q['source']==c['id']}
            self.assertEqual(actual,expected)


if __name__=='__main__':unittest.main()
