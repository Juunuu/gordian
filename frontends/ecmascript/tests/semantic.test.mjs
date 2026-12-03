import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import { offsets, canonical } from '../project.mjs';

const root=fileURLToPath(new URL('../../../',import.meta.url));
const python=process.env.PYTHON??'python3';
const frontend=path.join(root,'frontends/ecmascript/extract.py');
const cli=path.join(root,'gordian');
function run(...args) {
    const p=spawnSync(python,args,{encoding:'utf8',maxBuffer:16*1024*1024});
    assert.equal(p.status,0,p.stderr+'\n'+p.stdout);
    return p.stdout;
}
function fixture(t,files) {
    const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'gordian-ecma-'));
    t.after(()=>fs.rmSync(tmp,{recursive:true,force:true}));
    const src=path.join(tmp,'source');fs.mkdirSync(src);
    for(const [name,content] of Object.entries(files)) {
        const target=path.join(src,name);fs.mkdirSync(path.dirname(target),{recursive:true});fs.writeFileSync(target,content);
    }
    const capture=(name,integrated=false)=>{
        const dest=path.join(tmp,name);
        run(...(integrated?[cli,'extract','--frontend','ecmascript']:[frontend]),src,'--output',dest);
        run(cli,'verify',dest);
        return {dest,s:JSON.parse(fs.readFileSync(path.join(dest,'snapshot.json'),'utf8'))};
    };
    return {tmp,src,capture};
}
const file=(s,p)=>s.files.find(f=>f.path==='workspace/'+p);
function edge(s,from,to,kind,resolution) {
    return s.relationships.find(r=>r.from_file===file(s,from)?.id&&r.to_file===file(s,to)?.id&&r.kind===kind&&(!resolution||r.resolution===resolution));
}
function snippet(s,dest,r) {
    return fs.readFileSync(path.join(dest,'sources',r.site.file)).subarray(...r.site.bytes).toString('utf8');
}

test('canonical Unicode and UTF-8 offsets',()=>{
    assert.deepEqual([...offsets('한😀\r\nx',3)],[3,6,6,10,11,12,13]);
    assert.equal(canonical({'😀':1,'\uffff':2,'9':3,'10':4}), '{"10":4,"9":3,"￿":2,"😀":1}');
});
test('inferred JS, package imports, aliases, call evidence, Unicode and CommonJS',t=>{
    const f=fixture(t,{
        'package.json':JSON.stringify({name:'witness',type:'module',imports:{'#app/*':'./src/*.js'},scripts:{build:'exit 42'}}),
        'src/lib.js':'export function step(x) { return x+1; }\nexport class Box { run(){ return 1; } }',
        'src/barrel.js':'export { step as next, Box } from "./lib.js";',
        'src/main.js':'\ufeffimport { next, Box } from "#app/barrel";\nconst marker="한😀";\nexport const result=next(2);\nnew Box().run();\nexport const lazy=import("./lib.js");\nexport const unknown=(name)=>import(name);\nimport("missing-package");',
        'src/alias.js':'import { next } from "./barrel.js"; export { next as alias };',
        'src/shadow.cjs':'function require(name){return name;} require("./legacy.cjs");',
        'node_modules/dep/package.json':JSON.stringify({name:'dep',type:'module',exports:{types:'./index.d.ts',default:'./index.js'}}),
        'node_modules/dep/index.d.ts':'export function external(): number;',
        'src/external.js':'import { external } from "dep"; export const n=external();',
        'src/legacy.cjs':'module.exports = function legacy(){return 3;}',
        'src/use.cjs':'const legacy=require("./legacy.cjs"); legacy();',
        'src/bad.js':Buffer.from([0xff,0xfe,0xff]),
        'vendor/bundle.js':'throw Error("do not inventory");',
        'dist/generated.js':'throw Error("do not inventory");'
    });
    const {s,dest}=f.capture('one',true);
    assert.equal(s.schema,3);
    assert.equal(s.contexts.length,1);
    assert.ok(edge(s,'src/main.js','src/barrel.js','import'));
    assert.ok(edge(s,'src/barrel.js','src/lib.js','reexport'));
    assert.ok(edge(s,'src/alias.js','src/lib.js','reexport'));
    assert.ok(!s.relationships.some(r=>r.from_file===file(s,'src/shadow.cjs').id&&r.kind==='commonjs_require'));
    const dep=s.files.find(x=>x.path.endsWith('/dep/index.d.ts'));
    assert.ok(dep&&!dep.workspace&&!dep.inventoried&&!dep.available&&dep.referenced&&dep.active_contexts.length);
    assert.ok(s.relationships.some(r=>r.from_file===file(s,'src/external.js').id&&r.to_file===dep.id&&r.kind==='call'&&r.resolution==='contract'));
    const call=edge(s,'src/main.js','src/lib.js','call','resolved');assert.ok(call);
    assert.equal(snippet(s,dest,call),'next(2)');
    assert.ok(edge(s,'src/main.js','src/lib.js','construct'));
    assert.ok(edge(s,'src/main.js','src/lib.js','method_call','contract'));
    assert.ok(edge(s,'src/main.js','src/lib.js','dynamic_import'));
    assert.ok(edge(s,'src/use.cjs','src/legacy.cjs','commonjs_require'));
    assert.ok(s.relationships.some(r=>r.kind==='dynamic_import'&&r.resolution==='indirect'&&!r.to_file));
    assert.ok(s.relationships.some(r=>r.kind==='dynamic_import'&&r.resolution==='unresolved'));
    assert.equal(file(s,'src/bad.js').available,false);
    assert.ok(!file(s,'vendor/bundle.js')&&!file(s,'dist/generated.js'));
    const repeat=f.capture('repeat');assert.deepEqual(repeat.s,s);
});
test('configured TypeScript, aliases, overloads, contracts, inactive sources and offline pipeline',t=>{
    const config={compilerOptions:{target:'ES2022',module:'ESNext',moduleResolution:'Bundler',strict:true,baseUrl:'.',paths:{'@lib':['src/lib.ts']}},include:['src/**/*.ts'],exclude:['src/inactive.ts']};
    const f=fixture(t,{
        'tsconfig.json':JSON.stringify(config),
        'src/lib.ts':'export interface Work { run(): number }\nexport interface Work { name: string }\nexport class Base {}\nexport function f(x: number): number;\nexport function f(x: string): string;\nexport function f(x: number|string){return x;}',
        'src/main.ts':'import { Work, Base, f } from "@lib";\nexport class Engine extends Base implements Work {name="x";run(){return 1;}}\nexport function go(w:Work){return w.run();}\nexport const value=f(2);',
        'src/inactive.ts':'export const inactive=1;'
    });
    const {s,dest}=f.capture('one',true);
    assert.equal(file(s,'src/inactive.ts').active_contexts.length,0);
    assert.ok(edge(s,'src/main.ts','src/lib.ts','extends'));
    assert.ok(edge(s,'src/main.ts','src/lib.ts','implements','contract'));
    assert.ok(edge(s,'src/main.ts','src/lib.ts','type_reference'));
    assert.ok(edge(s,'src/main.ts','src/lib.ts','method_call','contract'));
    const call=edge(s,'src/main.ts','src/lib.ts','call','contract');assert.ok(call);
    assert.ok(Object.keys(call.evidence.locations).length>=1);
    for(const lens of ['combined','behaviour','structure','api']) {
        run(cli,'analyse',dest,'--lens',lens);
        run(cli,'verify',dest,'--analysis',path.join(dest,'analysis-'+lens+'.json'));
    }
    run(cli,'audit',dest,'--analysis',path.join(dest,'analysis-behaviour.json'),'--max-lines','100');
    run(cli,'verify',dest,'--audit',path.join(dest,'audit-community.json'));
    const briefing=run(cli,'context',dest,'--file','src/main.ts','--max-bytes','4096');
    assert.ok(Buffer.byteLength(briefing)<=4096);
    run(cli,'export',dest,'--analysis',path.join(dest,'analysis-combined.json'),'--output',path.join(f.tmp,'markdown'));
    run(cli,'export',dest,'--analysis',path.join(dest,'analysis-combined.json'),'--observatory','--output',path.join(f.tmp,'observatory'));
    fs.appendFileSync(path.join(f.src,'src/main.ts'),'\nexport const extra=f("two");\n');
    const after=f.capture('after');
    const comparison=path.join(f.tmp,'comparison.json');
    run(cli,'compare',dest,after.dest,'--detail','complete','--output',comparison);
    const result=JSON.parse(fs.readFileSync(comparison,'utf8'));
    assert.notEqual(result.compatibility.status,'not-comparable');
    assert.notEqual(result.compatibility.status,'incompatible');
    config.compilerOptions.strict=false;
    fs.writeFileSync(path.join(f.src,'tsconfig.json'),JSON.stringify(config));
    const changed=f.capture('changed');
    const incompatible=path.join(f.tmp,'incompatible.json');
    run(cli,'compare',dest,changed.dest,'--detail','complete','--output',incompatible);
    assert.equal(JSON.parse(fs.readFileSync(incompatible,'utf8')).compatibility.status,'not-comparable');
});
test('project references preserve configured dependency contexts',t=>{
    const f=fixture(t,{
        'tsconfig.json':JSON.stringify({files:[],references:[{path:'./lib'},{path:'./app'}]}),
        'lib/tsconfig.json':JSON.stringify({compilerOptions:{composite:true,module:'NodeNext',moduleResolution:'NodeNext',outDir:'../dist/lib'},include:['*.ts']}),
        'lib/index.ts':'export const n=1;',
        'app/tsconfig.json':JSON.stringify({compilerOptions:{composite:true,module:'NodeNext',moduleResolution:'NodeNext',outDir:'../dist/app'},references:[{path:'../lib'}],include:['*.ts']}),
        'app/index.ts':'import { n } from "../lib/index.js"; export const value=n;'
    });
    const {s}=f.capture('one');
    const app=s.contexts.find(c=>c.root==='workspace/app/tsconfig.json'), lib=s.contexts.find(c=>c.root==='workspace/lib/tsconfig.json');
    assert.ok(app&&lib&&app.deps.some(([,id])=>id===lib.id));
    assert.ok(file(s,'lib/index.ts').active_contexts.includes(lib.id));
    assert.ok(file(s,'app/index.ts').active_contexts.includes(app.id));
    assert.ok(edge(s,'app/index.ts','lib/index.ts','import'));
});


test('Tauri candidates require package or global API binding, retain dynamic selectors',t=>{
    const f=fixture(t,{
        'package.json':'{"type":"module"}',
        'node_modules/@tauri-apps/api/package.json':'{"name":"@tauri-apps/api","version":"2.0.0","exports":{"./core":{"types":"./core.d.ts"}}}',
        'node_modules/@tauri-apps/api/core.d.ts':'export function invoke(command: string): Promise<unknown>;',
        'src/main.js':"import {invoke as native} from '@tauri-apps/api/core';\n"+
            "native('package');\nexport function storage(invoke=globalThis.__TAURI__?.core?.invoke){invoke('default');invoke(name);}\n"+
            "globalThis.__TAURI__.core.invoke('global');\nfunction local(invoke){invoke('false');}\n"+
            "function shadow(globalThis){globalThis.__TAURI__.core.invoke('shadow');}"
    });
    const {s}=f.capture('tauri');
    const facts=s.relationships.map(r=>r.evidence.metadata?.boundary_candidate).filter(Boolean);
    assert.deepEqual(facts.map(x=>x.selector??'dynamic').sort(),['default','dynamic','global','package']);
    assert.ok(facts.every(x=>x.mechanism==='tauri.command'));
    assert.equal(s.producers.ecmascript.compatibility.boundary_facts['tauri.command'],1);
    assert.equal(s.boundary_resolution,undefined);
});
