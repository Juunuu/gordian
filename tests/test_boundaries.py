"""Independent canonical boundary witnesses, with no native toolchain dependency."""
import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from boundaries import resolve
from common import MapError
from compose import compose_bundles
from graph import project
from snapshot import digest, fingerprint, load_bundle, site_file, verify_snapshot, write_json


class Bundle:
    def __init__(self, root, producer, facts=None, compatibility=1):
        self.root = root
        root.mkdir()
        (root/'sources').mkdir()
        self.producer = producer
        self.data = {}
        self.s = dict(schema=3,producers={producer:{'compatibility':{
            'contract':compatibility, **({'boundary_facts':facts} if facts else {})}}},
            selection={},status='partial_static',limitations=[],coverage={'resolution_unresolved':0},
            diagnostics={},omitted_units=[],file_coverage=[],diagnostic_sites=[],
            contexts=[],modules=[],files=[],entities=[],relationships=[])

    def add(self, table, **row):
        ident = digest(row)
        self.s[table].append(dict(row,id=ident))
        return ident

    def context(self, package, root, member=True):
        return self.add('contexts',producer=self.producer,root=root,package=package,member=member,
                        label=package,anchor={'package':package,'root':root},configuration={},deps=[])

    def file(self, path, language, context, text):
        raw = text.encode('utf-8')
        ident = digest(path)
        self.data[ident] = raw
        (self.root/'sources'/ident).write_bytes(raw)
        self.s['files'].append(dict(id=ident,path=path,language=language,encoding='utf-8',
            scope='workspace',workspace=True,generated=False,available=True,
            sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),inventoried=True,
            active_contexts=[context],referenced=True,roles={'implementation':['fixture']}))
        return ident

    def site(self, file, text):
        data = text.encode('utf-8')
        a = self.data[file].index(data)
        return {'file':file,'bytes':[a,a+len(data)]}

    def entity(self, context, name, site=None, module=None):
        return self.add('entities',context=context,module=module,kind='function',
                        name=name,qualified=name,source=site)

    def relation(self, kind, context, site, owner=None, target=None, evidence=None, state='resolved'):
        dest = next((e['source'] for e in self.s['entities'] if e['id']==target),None)
        return self.add('relationships',kind=kind,facets=['behaviour'],context=context,
            site=site,owner=owner,target=target,target_site=None,
            from_file=site_file(site),to_file=site_file(dest),resolution=state,evidence=evidence or {})

    def candidate(self, ctx, site, mechanism, selector, binding):
        self.relation('call',ctx,site,state='indirect',evidence={'metadata':{'boundary_candidate':{
            'mechanism':mechanism,'selector':selector,'binding':binding}}})

    def finish(self):
        verify_snapshot(self.s)
        write_json(self.root/'snapshot.json',self.s)
        load_bundle(self.root)
        return self.root


def rust(root, *, registered=True, commented=False, ambiguous=False, compatibility=1, wrong_api=False):
    b = Bundle(root,'rust',compatibility=compatibility)
    tc = b.context('tauri','dependency/tauri',False)
    mc = b.context('tauri-macros','dependency/tauri-macros',False)
    for path in ['workspace/src-tauri/src/lib.rs'] + (['workspace/src-tauri/src/other.rs'] if ambiguous else []):
        c = b.context('app',path)
        macro = 'tauri::generate_handler![save, unused]'
        call = ('builder.other(' if wrong_api else 'builder.invoke_handler(')+macro+')'
        code = ('// ' if commented else '')+'#[tauri::command]\nfn save() {}\nfn unused() {}\nfn run() { '+call+'; }\n'
        f = b.file(path,'rust',c,code)
        mod = b.add('modules',context=c,path=['app'],source={'file':f,'bytes':None})
        b.entity(c,'save',b.site(f,'fn save() {}'),mod)
        b.entity(c,'unused',b.site(f,'fn unused() {}'),mod)
        owner = b.entity(c,'run',b.site(f,'fn run()'),mod)
        method = b.entity(tc,'other' if wrong_api else 'invoke_handler')
        # The semantic method and macro are two independent observations.
        if registered:
            b.relation('method',c,b.site(f,call),owner,method)
            b.relation('expands_macro',c,b.site(f,macro),owner,evidence={
                'references':{'defining_context':{'table':'contexts','id':mc}}})
        # Avoid duplicate identical external entities in the ambiguous witness.
        if ambiguous and len([e for e in b.s['entities'] if e['id']==method])>1:
            b.s['entities'].pop(-1)
    return b.finish()


def ecma(root, facts=True):
    b = Bundle(root,'ecmascript',{'tauri.command':1} if facts else None)
    c = b.context('frontend','workspace/package.json')
    f = b.file('workspace/src/client.js','javascript',c,
               "invoke('save');\ninvoke('unused');\ninvoke(name);\n")
    for text,selector in [("invoke('save')",'save'),("invoke('unused')",'unused'),('invoke(name)',None)]:
        b.candidate(c,b.site(f,text),'tauri.command',selector,'global-default')
    b.file('workspace/frontends/worker.mjs','javascript',c,'export const value=1;\n')
    return b.finish()


def python(root):
    b = Bundle(root,'python',{'process.script':1})
    c = b.context('python','workspace')
    f = b.file('workspace/frontends/launch.py','python',c,
               'run(worker)\nrun(missing)\nrun(dynamic)\n')
    for text,selector in [('run(worker)','workspace/frontends/worker.mjs'),
                          ('run(missing)','workspace/frontends/missing.mjs'),('run(dynamic)',None)]:
        b.candidate(c,b.site(f,text),'process.script',selector,'node')
    return b.finish()


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def capture(self, name, **options):
        directory = self.root/name
        directory.mkdir()
        inputs = [('rust',rust(directory/'rust',**options)),('ecma',ecma(directory/'ecma')),
                  ('python',python(directory/'python'))]
        compose_bundles(inputs,directory/'composed')
        snapshot,paths = load_bundle(directory/'composed')
        self.assertNotIn('boundary_resolution',snapshot)
        result = resolve(snapshot,paths)
        verify_snapshot(result)
        self.assertIs(resolve(result,paths),result)
        return result,paths,inputs

    @staticmethod
    def records(snapshot, kind):
        return [r for r in snapshot['relationships'] if r['kind']==kind]

    def test_tauri_and_process_contracts_and_lenses(self):
        s,paths,_ = self.capture('mixed')
        for name in ('tauri.command','process.script'):
            rows = self.records(s,name)
            self.assertEqual(sorted(r['resolution'] for r in rows),['contract','indirect','unresolved'])
            self.assertEqual(s['boundary_resolution'][name]['coverage'],
                             {'considered':3,'contract':1,'indirect':1,'unresolved':1})
        contract = next(r for r in self.records(s,'tauri.command') if r['resolution']=='contract')
        self.assertEqual(paths[contract['to_file']].read_bytes().count(b'fn save'),1)
        self.assertIn('handler_0',contract['evidence']['locations'])
        self.assertIn('registration_0',contract['evidence']['locations'])
        self.assertEqual(len(project(s,'behaviour')['edges']),2)
        self.assertEqual(len(project(s,'api')['edges']),1)
        self.assertEqual(len(project(s,'structure')['edges']),0)
        self.assertEqual(len(project(s,kinds=['process.script'])['edges']),1)

    def test_reject_unregistered_commented_ambiguous_and_wrong_method(self):
        for name,options in [('no-handler',{'registered':False}),('comment',{'commented':True}),
                             ('ambiguous',{'ambiguous':True}),('wrong-api',{'wrong_api':True})]:
            with self.subTest(name=name):
                s,_,_ = self.capture(name,**options)
                self.assertFalse(any(r['resolution']=='contract' for r in self.records(s,'tauri.command')))
                self.assertEqual(len(project(s,kinds=['tauri.command'])['edges']),0)

    def test_offline_order_and_legacy_producer(self):
        s,_,inputs = self.capture('first')
        compose_bundles(list(reversed(inputs)),self.root/'reversed')
        raw,paths = load_bundle(self.root/'reversed')
        self.assertEqual(fingerprint(s),fingerprint(resolve(raw,paths)))
        single,paths = load_bundle(inputs[1][1])
        self.assertIs(resolve(single,paths),single)
        compose_bundles([inputs[0],('old',ecma(self.root/'old',False))],self.root/'legacy')
        old,paths = load_bundle(self.root/'legacy')
        self.assertIs(resolve(old,paths),old)

    def test_integrity_of_report_and_origin(self):
        s,_,_ = self.capture('integrity')
        bad = copy.deepcopy(s)
        bad['boundary_resolution']['tauri.command']['coverage']['contract'] += 1
        with self.assertRaises(MapError):
            verify_snapshot(bad)
        bad = copy.deepcopy(s)
        row = next(r for r in self.records(bad,'tauri.command') if r['resolution']=='contract')
        row['evidence']['metadata']['selector'] = 'invented'
        row['id'] = digest({k:v for k,v in row.items() if k!='id'})
        with self.assertRaises(MapError):
            verify_snapshot(bad)

    def test_historical_destination_coverage(self):
        from compare import compare
        before,pa,_ = self.capture('before')
        after,pb,_ = self.capture('after',registered=False,compatibility=2)
        result = compare((before,pa),(after,pb))
        self.assertIn('tauri.command',result['compatibility']['boundary_resolution_warnings'])
        changes = [r for r in result['dependencies'] if r['status']!='retained']
        self.assertEqual(len(changes),1)
        self.assertEqual(changes[0]['status'],'no-longer-observed')
        self.assertTrue(any('tauri.command:' in v for v in changes[0]['limitations']))

    def test_cli_offline_publication(self):
        from capture import compose
        _,_,inputs = self.capture('original')
        dest = self.root/'published'
        compose([name+'='+str(path) for name,path in inputs],dest)
        s,_ = load_bundle(dest)
        self.assertTrue((dest/'vault'/'dependencies.json').is_file())
        self.assertEqual(len(project(s)['edges']),2)


if __name__=='__main__':
    unittest.main()
