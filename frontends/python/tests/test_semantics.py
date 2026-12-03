"""Independent Python semantic and trust-boundary witnesses."""
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
CORE = HERE.parents[1]
sys.path.insert(0, str(CORE))
from snapshot import fingerprint, load_bundle


class Witnesses(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base/'project'
        self.root.mkdir()

    def put(self, name, content):
        path = self.root/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode('utf-8') if isinstance(content,str) else content)
        return path

    def capture(self, name='bundle', *options):
        output = self.base/name
        subprocess.run([sys.executable,'-I',str(HERE/'extract.py'),str(self.root),
                        '--output',str(output),*map(str,options)],check=True)
        snapshot, sources = load_bundle(output)
        return snapshot, sources

    @staticmethod
    def edges(snapshot, origin, dest, kind, resolutions=('resolved','contract')):
        paths = {f['id']:f['path'] for f in snapshot['files']}
        return [r for r in snapshot['relationships'] if r['kind']==kind
                and paths.get(r['from_file'])=='workspace/'+origin
                and paths.get(r['to_file'])=='workspace/'+dest
                and r['resolution'] in resolutions]

    def test_process_candidates(self):
        self.put('launch.py',"""from pathlib import Path
import subprocess
import sys
HERE = Path(__file__).resolve().parent
subprocess.run(['node', str(HERE / 'worker.mjs')])
subprocess.run([sys.executable, './worker.py'], cwd=HERE)
subprocess.run(['node', 'ambient.mjs'])
subprocess.run(['node', str(HERE / 'worker.mjs')], shell=True)
def fake(subprocess):
    subprocess.run(['node', 'not_a_standard_api.mjs'])
""")
        self.put('worker.py','pass\n')
        s,_ = self.capture()
        facts=[r['evidence']['metadata']['boundary_candidate'] for r in s['relationships']
               if 'boundary_candidate' in r['evidence'].get('metadata',{})]
        self.assertEqual(sorted(f['selector'] or '' for f in facts),
                         ['','','workspace/worker.mjs','workspace/worker.py'])
        self.assertEqual(s['producers']['python']['compatibility']['boundary_facts']['process.script'],1)
        self.assertNotIn('boundary_resolution',s)

    def test_semantic_relationships(self):
        self.put('pyproject.toml','[project]\nname="witness"\nversion="0.1"\n')
        self.put('src/pkg/__init__.py','from .api import f as f, C as C\n')
        self.put('src/pkg/api.py', '''
class Base:
    def run(self): return 1
class C(Base):
    @property
    def value(self): return 2
    def run(self): return self.value
def f(): return C()
def deco(fn): return fn
''')
        self.put('src/consumer.py', '''
from pkg import C, f
from pkg.api import Base, deco
import pkg.api as api
from importlib import import_module
@deco
def work(cb, x: C) -> Base:
    obj = C()
    obj.run()
    obj.value
    f()
    api.f()
    cb()
    def inner():
        return f
    return inner
module = import_module('pkg.api')
unknown = import_module(variable)
class Derived(C, Base): pass
''')
        snap,_=self.capture()
        for kind in ('constructor','call','method_call','attribute_access','decorator',
                     'type_reference','inheritance','callable_reference','import','dynamic_import'):
            self.assertTrue(self.edges(snap,'src/consumer.py','src/pkg/api.py',kind),kind)
        self.assertTrue(self.edges(snap,'src/pkg/__init__.py','src/pkg/api.py','re_export'))
        self.assertTrue(any(r['kind']=='call' and r['resolution']=='indirect'
                            and r['target'] is None for r in snap['relationships']))
        self.assertTrue(any(r['kind']=='dynamic_import' and r['resolution']=='indirect'
                            for r in snap['relationships']))
        # The destination of an unknown callable parameter must not be guessed.
        self.assertFalse(any(r['kind']=='call' and r['resolution']=='resolved' and r['target']
                             and next(e for e in snap['entities'] if e['id']==r['target'])['kind']=='param'
                             for r in snap['relationships']))

    def test_namespace_stubs_and_extensionless(self):
        self.put('src/ns/definitions.py','def execute(): return 3\n')
        self.put('src/ns/contracts.pyi','class Contract: ...\n')
        self.put('src/ns/use.py','from .definitions import execute\nfrom .contracts import Contract\nexecute()\n')
        self.put('gordian','#!/usr/bin/env python3\nfrom ns.definitions import execute\nexecute()\n')
        snap,_=self.capture()
        self.assertTrue(self.edges(snap,'src/ns/use.py','src/ns/definitions.py','call'))
        self.assertTrue(self.edges(snap,'gordian','src/ns/definitions.py','call'))
        self.assertTrue(self.edges(snap,'src/ns/use.py','src/ns/contracts.pyi','import',('contract',)))

    def test_exact_source_and_determinism(self):
        raw=b'\xef\xbb\xbf'+('# \U0001f600\r\ndef café(): return 1\r\ncafé()\r\n').encode()
        self.put('unicode.py',raw)
        self.put('invalid.py',b'# coding: latin-1\nx="\xe9"\n')
        self.put('syntax_error.py','def broken(:\n')
        a,sources=self.capture('one')
        b,_=self.capture('two')
        self.assertEqual(fingerprint(a),fingerprint(b))
        files={f['path']:f for f in a['files']}
        source=files['workspace/unicode.py']
        self.assertEqual(sources[source['id']].read_bytes(),raw)
        self.assertFalse(files['workspace/invalid.py']['available'])
        self.assertEqual(files['workspace/syntax_error.py']['active_contexts'],[])
        call=next(r for r in a['relationships'] if r['kind']=='call' and r['from_file']==source['id'])
        lo,hi=call['site']['bytes']
        self.assertEqual(raw[lo:hi],'café'.encode())
        lo,hi=call['target_site']['bytes']
        self.assertEqual(raw[lo:hi],'café'.encode())

    def test_no_execution_or_project_cache(self):
        marker=self.base/'executed'
        effect=f"open({str(marker)!r}, 'w').write('executed')\n"
        self.put('payload.py',effect+'def f(): return 1\n')
        self.put('gi.py',effect+'def use(): return 2\n')
        self.put('sitecustomize.py',effect)
        self.put('usercustomize.py',effect)
        self.put('setup.py',effect)
        self.put('conftest.py',effect)
        self.put('test.pth','import payload\n')
        self.put('.venv/pyvenv.cfg','home = /nonexistent\n')
        interpreter=self.put('.venv/bin/python','#!/bin/sh\ntouch '+str(marker)+'\n')
        interpreter.chmod(0o755)
        self.put('.jedi/project.json',json.dumps({'environment_path':str(self.root/'.venv/bin/python')}))
        self.put('main.py','from payload import f\nimport gi\nf()\ngi.use()\n')
        snap,_=self.capture()
        self.assertTrue(self.edges(snap,'main.py','payload.py','call'))
        self.assertFalse(marker.exists())
        self.assertFalse(any(p.name=='__pycache__' for p in self.root.rglob('*')))
        self.assertFalse(any('.venv/' in f['path'] for f in snap['files']))

    def test_ambiguity_and_forward_reference(self):
        self.put('a.py','def f(): pass\n')
        self.put('b.py','def f(): pass\n')
        self.put('main.py','if flag:\n from a import f\nelse:\n from b import f\nf()\ndef g(x: "Missing"): pass\n')
        snap,_=self.capture()
        calls=[r for r in snap['relationships'] if r['kind']=='call']
        self.assertTrue(any(r['resolution']=='indirect' and r['target'] is None
                            and len(r['evidence']['references'])==2 for r in calls))
        self.assertTrue(any(r['kind']=='type_reference' and r['resolution']=='unresolved'
                            for r in snap['relationships']))

    @unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('cc'),
                         'Optional native execution witness requires Linux cc')
    def test_native_extension_is_not_loaded(self):
        marker=self.base/'native-executed'
        src=self.base/'extension.c'
        src.write_text('#include <stdio.h>\n__attribute__((constructor)) void run(void) {'
                       'FILE *f=fopen('+json.dumps(str(marker))+',"w"); if(f) fclose(f);}\n')
        dep=self.base/'deps'
        dep.mkdir()
        subprocess.run(['cc','-shared','-fPIC',str(src),'-o',str(dep/'payload.so')],check=True)
        (dep/'execute.pth').write_text('import payload\n')
        self.put('main.py','import payload\npayload.run()\n')
        snap,_=self.capture('native','--dependency-path',dep)
        self.assertFalse(marker.exists())
        self.assertTrue(any(r['kind']=='import' and r['resolution']=='unresolved'
                            for r in snap['relationships']))

    def test_dependency_path_and_configuration(self):
        dep=self.base/'deps'
        dep.mkdir()
        (dep/'external.pyi').write_text('def send() -> int: ...\n',encoding='utf-8')
        self.put('script.py','from external import send\nsend()\n')
        a,_=self.capture('without')
        b,_=self.capture('with','--dependency-path',dep)
        self.assertNotEqual(a['selection'],b['selection'])
        external={f['id'] for f in b['files'] if not f['workspace']}
        self.assertTrue(any(r['kind']=='call' and r['to_file'] in external and
                            r['resolution']=='contract' for r in b['relationships']))
        self.assertFalse(any(r['kind']=='call' and r['resolution']=='resolved' for r in a['relationships']))


if __name__=='__main__':
    unittest.main()
