"""Independent P9 composition, discovery and publication witnesses."""
import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import capture
from common import MapError
from compose import compose_bundles
from snapshot import digest, fingerprint, load_bundle, write_json
from graph import project
from compare import compare


def fixture(directory, name, *, shared=False, content=b'example\n', degraded=False, edge=True):
    directory.mkdir()
    (directory/'sources').mkdir()
    s=dict(schema=3,producers={name:{'compatibility':{'contract':3}}},
           selection={'mode':'fixture'},status='degraded_static' if degraded else 'partial_static',
           limitations=['Static fixture'],coverage={'resolution_unresolved':0},
           diagnostics={'errors':1 if degraded else 0},omitted_units=[],file_coverage=[],diagnostic_sites=[],
           contexts=[],modules=[],files=[],entities=[],relationships=[],
           provenance={'revision':'fixture','inputs':{}})
    def add(table,**row):
        i=digest(row);s[table].append(dict(row,id=i));return i
    c=add('contexts',producer=name,root='workspace/'+name,package=name,member=True,
          label=name,anchor={'name':name},configuration={},deps=[])
    def source(path):
        i=digest(path);(directory/'sources'/i).write_bytes(content)
        s['files'].append(dict(id=i,path=path,language='fixture',encoding='utf-8',scope='workspace',
            workspace=True,generated=False,available=True,sha256=hashlib.sha256(content).hexdigest(),
            bytes=len(content),inventoried=True,active_contexts=[c],referenced=True,roles={'implementation':[name]}))
        return i
    a=source('workspace/'+name+'/a')
    b=source('workspace/shared' if shared else 'workspace/'+name+'/b')
    def entity(f):
        return add('entities',context=c,module=None,kind='function',name='f',qualified='f',source={'file':f,'bytes':[0,1]})
    ea,eb=entity(a),entity(b)
    if edge:
        add('relationships',kind='call',facets=['behaviour'],context=c,owner=ea,target=eb,
            site={'file':a,'bytes':[0,1]},target_site=None,from_file=a,to_file=b,resolution='resolved',
            evidence={'references':{'definition':{'table':'entities','id':eb}}})
    write_json(directory/'snapshot.json',s)
    load_bundle(directory)
    return directory


class Polyglot(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)

    def test_merge_source_membership_and_determinism(self):
        a=fixture(self.root/'a','a',shared=True)
        b=fixture(self.root/'b','b',shared=True)
        inputs=[('a:.',a),('b:.',b)]
        one,two=self.root/'one',self.root/'two'
        compose_bundles(inputs,one)
        compose_bundles(list(reversed(inputs)),two)
        s,paths=load_bundle(one)
        self.assertEqual(fingerprint(s),fingerprint(load_bundle(two)[0]))
        self.assertEqual((one/'snapshot.json').read_bytes(),(two/'snapshot.json').read_bytes())
        self.assertEqual(set(s['producers']),{'a','b'})
        self.assertEqual(len(paths),3)
        f=next(f for f in s['files'] if f['path']=='workspace/shared')
        self.assertEqual(len(f['active_contexts']),2)
        self.assertEqual(f['roles'],{'implementation':['a','b']})
        self.assertEqual(len(project(s)['edges']),2)
        self.assertEqual(len(s['relationships']),2)

    def test_conflicting_source_is_rejected(self):
        a=fixture(self.root/'a','a',shared=True)
        b=fixture(self.root/'b','b',shared=True,content=b'changed\n')
        dest=self.root/'out'
        with self.assertRaises(MapError):
            compose_bundles([('a:.',a),('b:.',b)],dest)
        self.assertFalse(dest.exists())

    def test_changed_producer_does_not_qualify_unrelated_pair(self):
        for tag,changed in [('before',False),('after',True)]:
            a=fixture(self.root/(tag+'-a'),'a',degraded=changed,edge=not changed)
            b=fixture(self.root/(tag+'-b'),'b',edge=not changed)
            compose_bundles([('a:.',a),('b:.',b)],self.root/tag)
        r=compare(load_bundle(self.root/'before'),load_bundle(self.root/'after'))
        self.assertEqual(r['compatibility']['producer_coverage_warnings'],['a'])
        self.assertFalse(r['compatibility']['global_coverage_warning'])
        rows={p['before']['paths'][0]:p['status'] for p in r['dependencies']}
        self.assertEqual(rows,{'workspace/a/a':'no-longer-observed','workspace/b/a':'observed-removal'})

    def test_discovery_nested_cargo_and_extensionless_python(self):
        root=self.root/'repo';root.mkdir()
        (root/'main.ts').write_text('export const x = 1;\n')
        (root/'cli').write_text('#!/usr/bin/env python3\npass\n')
        (root/'src-tauri').mkdir()
        (root/'src-tauri/Cargo.toml').write_text('[workspace]\nmembers=["app"]\n')
        (root/'src-tauri/app').mkdir()
        (root/'src-tauri/app/Cargo.toml').write_text('[package]\nname="app"\nversion="0.1.0"\n')
        (root/'other').mkdir()
        (root/'other/Cargo.toml').write_text('[package]\nname="other"\nversion="0.1.0"\n')
        (root/'target').mkdir()
        (root/'target/Cargo.toml').write_text('ignored invalid content')
        plan, inputs=capture.discover(root)
        self.assertEqual({(name,scope.relative_to(root).as_posix()) for name,scope,_,_ in plan},
            {('ecmascript','.'),('python','.'),('rust','src-tauri'),('rust','other')})
        self.assertIn('cli',inputs)
        self.assertNotIn('target/Cargo.toml',inputs)

    def test_discovery_detached_cargo_members(self):
        root=self.root/'repo';root.mkdir()
        manifests={
            'detached/package': '[package]\nname="detached"\nedition.workspace=true\n',
            'detached/dependency': '[package]\nname="dependency"\nversion="0.1.0"\n[dependencies]\nserde.workspace=true\n',
            'detached/build': '[package]\nname="build"\nversion="0.1.0"\n[build-dependencies]\ncc.workspace=true\n',
            # 'target' directories are deliberately excluded by capture inventory.
            'detached/target-dependency': '[package]\nname="target"\nversion="0.1.0"\n[target.\'cfg(unix)\'.dev-dependencies]\nlibc.workspace=true\n',
            'detached/lints': '[package]\nname="lints"\nversion="0.1.0"\n[lints]\nworkspace=true\n',
            'standalone': '[package]\nname="standalone"\nversion="0.1.0"\n[package.metadata]\nworkspace=true\n',
            'workspace': '[workspace]\nmembers=["member"]\nexclude=["excluded", "detached"]\n[workspace.package]\nedition="2024"\n',
            'workspace/member': '[package]\nname="member"\nversion="0.1.0"\nedition.workspace=true\n',
            'workspace/excluded': '[package]\nname="excluded"\nversion="0.1.0"\n',
            'workspace/detached': '[package]\nname="detached"\nversion="0.1.0"\nedition.workspace=true\n',
        }
        for directory,manifest in manifests.items():
            path=root/directory/'Cargo.toml'
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(manifest)
        plan,inputs=capture.discover(root)
        self.assertEqual({scope.relative_to(root).as_posix() for name,scope,_,_ in plan if name=='rust'},
                         {'standalone','workspace','workspace/excluded'})
        self.assertTrue(all(directory+'/Cargo.toml' in inputs for directory in manifests))
        # A declared but missing workspace is still an explicit configuration error.
        (root/'detached/package/Cargo.toml').write_text(
            '[package]\nname="detached"\nworkspace="../missing"\n')
        with self.assertRaises(MapError):
            capture.discover(root)

    def test_failed_or_changed_capture_never_publishes(self):
        root=self.root/'repo';root.mkdir()
        for name in ('a','b'):
            (root/name).mkdir()
            for f in ('a','b'):
                (root/name/f).write_bytes(b'example\n')
        plan=[('a',root,Path('a'),False),('b',root,Path('b'),False)]
        dest=self.root/'out'
        def invoke(frontend,scope,output,args):
            if frontend==Path('b'):
                raise MapError('producer failed')
            fixture(output,frontend.name)
        with patch.object(capture,'discover',return_value=(plan,{})),patch.object(capture,'invoke',side_effect=invoke):
            with self.assertRaises(MapError):
                capture.extract(root,dest)
        self.assertFalse(dest.exists())
        def changed(frontend,scope,output,args):
            fixture(output,frontend.name)
        with patch.object(capture,'discover',side_effect=[(plan,{}),(plan,{'changed':'hash'})]),patch.object(capture,'invoke',side_effect=changed):
            with self.assertRaises(MapError):
                capture.extract(root,dest)
        self.assertFalse(dest.exists())
        with patch.object(capture,'discover',return_value=(plan,{})),patch.object(capture,'invoke',side_effect=changed):
            capture.extract(root,dest)
        self.assertEqual(set(load_bundle(dest)[0]['producers']),{'a','b'})
        self.assertTrue((dest/'vault/dependencies.json').is_file())


if __name__=='__main__':
    unittest.main()
