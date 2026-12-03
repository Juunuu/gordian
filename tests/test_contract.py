"""Independent non-language-shaped contract witness; no frontend imports."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from common import MapError
from snapshot import digest, verify_snapshot, write_json, load_bundle
from graph import project


def neutral_bundle(root):
    root.mkdir(); (root/'sources').mkdir()
    s=dict(schema=3, producers={'display':{'compatibility':{'rules':1}},
                               'data':{'compatibility':{'rules':2}}},
           selection={}, status='partial_static', limitations=['Synthetic observations only.'],
           omitted_units=[],coverage={'resolution_unresolved':1},diagnostics={},file_coverage=[],diagnostic_sites=[],
           contexts=[],modules=[],files=[],entities=[],relationships=[])
    def add(table,**fields):
        i=digest(fields);s[table].append(dict(id=i,**fields));return i
    def context(producer,path):
        return add('contexts',producer=producer,root=path,package=producer,label=producer,
                   member=True,anchor={'name':producer},configuration={'mode':'fixed'},deps=[])
    a='workspace/Panel.view';b='workspace/Record.schema';c='workspace/unused.conf'
    ca=context('display',a);cb=context('data',b)
    def source(path,language,active):
        data='한글 example\n'.encode('utf-8');i=digest(path)
        (root/'sources'/i).write_bytes(data)
        s['files'].append(dict(id=i,path=path,language=language,encoding='utf-8',scope='workspace',
             workspace=True,generated=False,available=True,sha256=hashlib.sha256(data).hexdigest(),
             bytes=len(data),inventoried=True,active_contexts=active,referenced=bool(active),roles={'implementation':['fixture']} if active else {}))
        return i
    fa=source(a,'view',[ca]);fb=source(b,'schema',[cb]);fc=source(c,'configuration',[])
    sa=dict(file=fa,bytes=[0,6]);sb=dict(file=fb,bytes=[0,6])
    ea=add('entities',module=None,context=ca,kind='panel',name='Panel',qualified='display.Panel',source=sa)
    eb=add('entities',module=None,context=cb,kind='record',name='Record',qualified='data.Record',source=sb)
    def edge(kind,facets,context,owner,target,site,origin,dest,resolution='resolved',evidence=None):
        return add('relationships',kind=kind,facets=facets,context=context,owner=owner,target=target,site=site,
                   target_site=None,from_file=origin,to_file=dest,resolution=resolution,evidence=evidence or {})
    derived=dict(derived_bytes=[0,1],origin=sa,mapping=sa,attributed_file=fa,derivation='template')
    first=edge('renders_record',['behaviour','structure'],ca,ea,eb,derived,fa,fb,evidence={
        'metadata':{'note':'synthetic'},'references':{'definition':{'table':'entities','id':eb}},
        'locations':{'original':sa}})
    edge('declares_consumer',['api'],cb,eb,ea,sb,fb,fa,resolution='contract')
    edge('late_lookup',['behaviour'],ca,ea,None,sa,fa,None,resolution='unresolved')
    s['file_coverage']=[dict(context=ca,site=sa,considered=2,unresolved=1,diagnostic_count=0),
                        dict(context=cb,site=sb)]
    verify_snapshot(s);write_json(root/'snapshot.json',s)
    return s,fa,fb,fc,first


class Contract(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.bundle=self.root/'bundle';self.s,self.a,self.b,self.c,self.first=neutral_bundle(self.bundle)
    def test_generic_integrity_and_lenses(self):
        pairs=lambda lens: {(p['source'],p['target']) for p in project(self.s,lens)['edges']}
        self.assertEqual(pairs('combined'),{(self.a,self.b),(self.b,self.a)})
        self.assertEqual(pairs('behaviour'),{(self.a,self.b)})
        self.assertEqual(pairs('structure'),{(self.a,self.b)})
        self.assertEqual(pairs('api'),{(self.b,self.a)})
        self.assertEqual(project(self.s)['nodes'][self.c]['status'],'inactive')
        self.assertEqual(len(project(self.s,kinds=['renders_record'])['edges']),1)
        tampered=copy.deepcopy(self.s);r=next(r for r in tampered['relationships'] if r['id']==self.first)
        r['evidence']['references']['definition']['id']='bad'
        r['id']=digest({k:v for k,v in r.items() if k!='id'})
        with self.assertRaises(MapError):verify_snapshot(tampered)
    def test_frontend_free_pipeline(self):
        core=self.root/'core';core.mkdir()
        for p in ROOT.glob('*.py'):shutil.copyfile(p,core/p.name)
        shutil.copytree(ROOT/'boundaries',core/'boundaries',ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(ROOT/'gordian',core/'gordian')
        self.assertFalse((core/'frontends').exists())
        env=dict(os.environ,PATH=str(self.root/'no-programs'))
        def cli(*args):
            p=subprocess.run([sys.executable,str(core/'gordian'),*map(str,args)],env=env,capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr);return p.stdout
        cli('verify',self.bundle)
        an=self.root/'analysis.json';cli('analyse',self.bundle,'--lens','combined','--output',an)
        au=self.root/'audit.json';cli('audit',self.bundle,'--analysis',an,'--max-lines','20','--output',au)
        cli('verify',self.bundle,'--analysis',an,'--audit',au)
        brief=cli('context',self.bundle,'--file','Panel.view')
        self.assertLessEqual(len(brief.encode('utf-8')),2048)
        raw=cli('context',self.bundle,'--file','Panel.view','--format','json','--max-bytes','4096')
        self.assertLessEqual(len(raw.encode('utf-8')),4096)
        self.assertTrue(json.loads(raw)['summary']['matched_records'])
        out=self.root/'vault';cli('export',self.bundle,'--analysis',an,'--audit',au,'--observatory','--output',out)
        self.assertEqual(json.loads((out/'gordian'/'manifest.json').read_text())['schema'],3)
        self.assertTrue(any('```view' in p.read_text() for p in (out/'files').rglob('*.md')))
        after=self.root/'after';shutil.copytree(self.bundle,after)
        s=copy.deepcopy(self.s);s['relationships']=[r for r in s['relationships'] if r['id']!=self.first]
        write_json(after/'snapshot.json',s)
        comparison=self.root/'comparison.json'
        cli('compare',self.bundle,after,'--detail','complete','--output',comparison)
        self.assertTrue(comparison.is_file())
        # An external producer can be an ordinary executable with no knowledge of graph algorithms.
        frontend=self.root/'fixture_frontend.py'
        frontend.write_text('import argparse,shutil\np=argparse.ArgumentParser()\np.add_argument("workspace")\np.add_argument("--output")\na=p.parse_args()\nshutil.copytree(a.workspace,a.output)\n')
        extracted=self.root/'extracted';cli('extract',self.bundle,'--frontend',frontend,'--output',extracted)
        cli('verify',extracted);self.assertEqual(load_bundle(extracted)[0],self.s)


if __name__=='__main__':unittest.main()
