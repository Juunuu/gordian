import copy
import json
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frontends.rust.capture import assemble, reconcile, MapError, HOST
from frontends.rust.rustc_capture import is_compilation
from frontends.rust.normalize import RustSnapshot
from snapshot import verify_snapshot, write_json
from graph import project
from vault import write_vault

def wire(rows):
    """Construct test-only compact records from readable fixture descriptions."""
    records=[]; crates={}; modules={}; entities={}; files={}
    def c(x): return crates.setdefault(x['hir_id'],len(crates))
    def f(path):
        if path not in files:
            files[path]=len(files);records.append(dict(kind='file_def',id=files[path],path=path))
        return files[path]
    def span(site):
        if site is None:return None
        return dict(site,file=f(site['file']))
    def m(x):
        key=(c(x['crate']),x['module_key'])
        if key not in modules:
            modules[key]=len(modules)
            records.append(dict(kind='module_def',id=modules[key],crate=key[0],module=x['module'],module_source=span(x['module_source'])))
        return modules[key]
    def e(x):
        if x is None:return None
        key=(m(x['context']),x['entity_key'])
        if key not in entities:
            entities[key]=len(entities)
            records.append(dict(kind='entity_def',id=entities[key],context=key[0],name=x['name'],entity_kind=x['entity_kind'],source=span(x['source'])))
        return entities[key]
    for row in rows:
        r=copy.deepcopy(row)
        if r['kind']=='crate':r['context']['hir_id']=c(r['context'])
        elif r['kind']=='item':r['owner']=e(r['owner'])
        elif r['kind']=='relation':
            r['owner']=e(r['owner']);r['site']=span(r['site']);r['fact']['target']=e(r['fact']['target'])
        elif r['kind']=='reference':r['context']=m(r['context']);r['site']=span(r['site']);r['target']=e(r['target'])
        records.append(r)
    return records+[{'kind':'end'}]


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'repo';self.root.mkdir();self.lib=self.root/'lib.rs';self.socket=self.root/'socket.rs'
        self.lib.write_text('mod socket; fn work() { socket::send(); }\n');self.socket.write_text('pub fn send() {}\n');(self.root/'orphan.rs').write_text('// orphan\n')
        self.manifest=self.root/'Cargo.toml';self.manifest.write_text('[package]\nname="fixture"\nversion="0.1.0"\n')
        self.metadata={'workspace_members':['pkg'],'packages':[{'id':'pkg','name':'fixture','version':'0.1.0','manifest_path':str(self.manifest),'targets':[{'name':'fixture','src_path':str(self.lib),'kind':['lib'],'edition':'2024'}]}]}
        self.u=dict(root=str(self.lib),name='fixture',package='fixture',version='0.1.0',package_id='pkg',manifest=str(self.manifest),target_name='fixture',target_kind=['lib'],edition='2024',target=HOST,host_unit=False,test=False,member=True,cfg=['unix'],env={},artifacts=[],deps=[])
        self.c={'root':str(self.lib),'hir_id':'c','cfg_atoms':['unix','true'],'unit':0}
        self.m={'crate':self.c,'module':[],'module_key':'m','module_source':{'file':str(self.lib),'bytes':[0,len(self.lib.read_bytes())]}}
        self.s={'crate':self.c,'module':['socket'],'module_key':'s','module_source':{'file':str(self.socket),'bytes':[0,len(self.socket.read_bytes())]}}
        self.owner={'context':self.m,'entity_kind':'function','entity_key':'work','name':'work','source':{'file':str(self.lib),'bytes':[12,40]}}
        self.dest={'context':self.s,'entity_kind':'function','entity_key':'send','name':'send','source':{'file':str(self.socket),'bytes':[0,16]}}
        self.rows=[{'kind':'crate','context':self.c,'dependencies':[]},
                   {'kind':'item','owner':self.owner},{'kind':'item','owner':self.dest},
                   {'kind':'relation','owner':self.owner,'site':{'file':str(self.lib),'bytes':[24,38]},'fact':{'relation':'call','resolution':'function','target':self.dest}},
                   {'kind':'relation','owner':self.owner,'site':{'file':str(self.lib),'bytes':[24,38]},'fact':{'relation':'call','resolution':'function_pointer','target':None}},
                   {'kind':'reference','context':self.m,'site':{'file':str(self.lib),'bytes':[24,30]},'role':'reference','target':self.dest}]
    def snap(self,rows=None,units=None):
        s=RustSnapshot(self.root,self.metadata,[self.u] if units is None else units,[],wire(self.rows if rows is None else rows),{})
        return s,s.convert()
    def test_graph_and_vault(self):
        s,d=self.snap();verify_snapshot(d);g=project(d)
        self.assertEqual(len(g['nodes']),3);self.assertEqual(len(g['edges']),1)
        self.assertEqual(g['edges'][0]['kinds'],['call','reference'])
        self.assertEqual(len(g['edges'][0]['evidence']),2)
        self.assertEqual(d['coverage']['resolution_indirect'],1)
        self.assertEqual(d['coverage']['active_workspace_files'],2)
        v=Path(self.temp.name)/'vault';notes=write_vault(v,d,g,s.path_by_id)
        src=(v/notes[g['edges'][0]['source']]).read_text();dest=(v/notes[g['edges'][0]['target']]).read_text()
        self.assertIn('[[files/workspace/socket.rs|workspace/socket.rs]]',src);self.assertIn('workspace/lib.rs — call, reference',dest);self.assertNotIn('[[files/workspace/lib.rs|',dest)
        self.assertIn('socket::send()',src);self.assertIn('partial_static',(v/'Overview.md').read_text())
    def test_determinism_under_reordering(self):
        self.assertEqual(self.snap()[1],self.snap(list(reversed(self.rows)))[1])
    def test_cfg_mismatch(self):
        rows=copy.deepcopy(self.rows);rows[0]['context']['cfg_atoms']=['windows']
        with self.assertRaises(MapError):self.snap(rows)
    def test_missing_unit(self):
        with self.assertRaises(MapError):self.snap(self.rows,[self.u,self.u])
    def test_entity_collision(self):
        rows=copy.deepcopy(self.rows); entity=copy.deepcopy(self.dest);entity['entity_key']='another';rows.append({'kind':'item','owner':entity})
        with self.assertRaises(MapError):self.snap(rows)
    def test_module_collision(self):
        rows=copy.deepcopy(self.rows);entity=copy.deepcopy(self.dest);entity['context']['module_key']='another';rows.append({'kind':'item','owner':entity})
        with self.assertRaises(MapError):self.snap(rows)
    def test_bounds(self):
        rows=copy.deepcopy(self.rows);rows[3]['site']['bytes']=[1000,1010]
        with self.assertRaises(MapError):self.snap(rows)
    def test_capture_order_independence(self):
        args=['--emit=metadata','--out-dir',str(self.root),'--edition=2024','--crate-name','fixture',str(self.lib),'--target='+HOST,'--crate-type=lib']
        r=dict(args=args,cwd=str(self.root),env={'CARGO_MANIFEST_PATH':str(self.manifest)},cfg=['unix'],print_exit=0,exit=0,artifacts=[str(self.root/'libfixture.rmeta')])
        units,project,omitted=assemble([r],self.metadata,'/sysroot')
        self.assertEqual(units[0]['root'],str(self.lib));self.assertTrue(project['exact_crate_cfg']);self.assertFalse(omitted)
        r['args'] += ['--extern','missing=/does/not/exist.rmeta']
        with self.assertRaises(MapError): assemble([r],self.metadata,'/sysroot')
    def test_distinct_units(self):
        rows=copy.deepcopy(self.rows);second=copy.deepcopy(self.u);second['test']=True;second['cfg']=['unix','test'];ctx=dict(self.c,hir_id='c2',unit=1,cfg_atoms=['unix','test']);rows.append({'kind':'crate','context':ctx,'dependencies':[]})
        _,d=self.snap(rows,[self.u,second]);self.assertEqual(len(d['contexts']),2)
    def test_source_change_blocks_vault(self):
        s,d=self.snap();g=project(d);self.lib.write_text('// changed')
        with self.assertRaises(MapError):write_vault(Path(self.temp.name)/'vault',d,g,s.path_by_id)

    def test_probe_admission(self):
        args=['--crate-name','probe','--out-dir','/tmp','--emit=metadata']
        self.assertFalse(is_compilation(args));self.assertTrue(is_compilation(args+['--json=artifacts,diagnostic-rendered-ansi']))
        self.assertTrue(is_compilation(args+['--json','artifacts']))
    def test_missing_artifact_variant(self):
        u=dict(self.u,artifacts=[str(self.root/'lib.rmeta')]); second=dict(u,test=True,artifacts=[str(self.root/'test.rmeta')])
        msg=dict(reason='compiler-artifact',package_id='pkg',target=self.metadata['packages'][0]['targets'][0],profile={'test':False},features=[],filenames=u['artifacts'])
        reconcile([msg],[u],[])
        with self.assertRaises(MapError):reconcile([msg],[u,second],[])
        with self.assertRaises(MapError):reconcile([dict(msg,filenames=second['artifacts'])],[u],[])
    def test_reference_does_not_establish_membership(self):
        rows=[r for r in self.rows if not (r['kind']=='item' and r['owner']==self.dest)]
        _,d=self.snap(rows)
        f=next(f for f in d['files'] if f['path'].endswith('socket.rs'))
        self.assertTrue(f['referenced']);self.assertTrue(f['inventoried']);self.assertFalse(f['active_contexts'])
    def test_truncated_stream(self):
        with self.assertRaises(MapError):RustSnapshot(self.root,self.metadata,[self.u],[],wire(self.rows)[:-1],{})
    def test_export_and_verify_without_engine(self):
        converter,s=self.snap();g=project(s)
        bundle=Path(self.temp.name)/'bundle';bundle.mkdir();(bundle/'sources').mkdir()
        for f in s['files']:
            if f['workspace'] and f['available']:
                (bundle/'sources'/f['id']).write_bytes(converter.path_by_id[f['id']].read_bytes())
        write_vault(bundle/'vault',s,g,converter.path_by_id)
        write_json(bundle/'snapshot.json',s)
        cli=Path(__file__).resolve().parents[1]/'gordian'
        output=bundle/'exported'
        for args in [('verify',str(bundle)),('export',str(bundle),'--output',str(output))]:
            subprocess.run([sys.executable,str(cli),*args],check=True,capture_output=True)
        for f in (bundle/'vault').rglob('*.md'):
            self.assertEqual(f.read_bytes(),(output/f.relative_to(bundle/'vault')).read_bytes())
        (bundle/'sources'/next(f['id'] for f in s['files'] if f['path'].endswith('lib.rs'))).write_text('tampered')
        self.assertNotEqual(subprocess.run([sys.executable,str(cli),'verify',str(bundle)],capture_output=True).returncode,0)
    def test_invalid_snapshot(self):
        _,d=self.snap();d['relationships'][0]['to_file']='fake'
        with self.assertRaises(MapError):verify_snapshot(d)

if __name__=='__main__':unittest.main()
