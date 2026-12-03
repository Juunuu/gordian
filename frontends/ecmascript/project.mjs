import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';

export const hash = bytes => createHash('sha256').update(bytes).digest('hex');
const cpCompare = (a,b) => {
    // Ordinary ASCII keys need no code-point allocation; supplementary keys
    // must sort like Python, not in JavaScript UTF-16 code-unit order.
    if(!/[\uD800-\uDFFF]/.test(a+b)) return a<b?-1:a>b?1:0;
    const x=Array.from(a,c=>c.codePointAt(0)), y=Array.from(b,c=>c.codePointAt(0));
    for(let i=0;i<Math.min(x.length,y.length);i++) if(x[i]!==y[i]) return x[i]-y[i];
    return x.length-y.length;
};
export function canonical(value) {
    if (Array.isArray(value)) return '['+value.map(canonical).join(',')+']';
    if (value !== null && typeof value === 'object') return '{'+Object.keys(value).sort(cpCompare).map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';
    if (typeof value === 'number' && !Number.isSafeInteger(value)) throw Error('Nonportable canonical number');
    if (value === undefined) throw Error('Undefined canonical value');
    return JSON.stringify(value);
}
export const id = value => hash(canonical(value));
export const slash = p => p.split(path.sep).join('/');
export const source = p => /\.(?:[cm]?[jt]s|[jt]sx)$/i.test(p);
export const declaration = p => /\.d\.[cm]?ts$/i.test(p);
const ignored = new Set(['.git','node_modules','vendor','vendors','dist','build','out','coverage','target','.build','.cache','.next','.nuxt','.turbo','.venv','.obsidian','venv','virtualenv','site-packages','dist-packages','__pycache__']);
const decoder = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true});
const compilerLib = path.dirname(fileURLToPath(import.meta.resolve('typescript')));
export function inside(root,p) {
    const r=path.relative(root,p);
    return r==='' || (!path.isAbsolute(r) && r!=='..' && !r.startsWith('..'+path.sep));
}
export function offsets(text, bom=0) {
    const result=new Uint32Array(text.length+1);
    let i=0, n=bom;
    for(const c of text) {
        result[i]=n;
        if(c.length===2) result[i+1]=n; // compiler token boundaries never bisect a surrogate pair
        i+=c.length; n+=Buffer.byteLength(c,'utf8'); result[i]=n;
    }
    result[0]=bom;
    return result;
}

export function discover(root) {
    const captured=new Map(), failed=new Set(), excluded=new Set(), diagnostics=[], omitted=[];
    const abs=p=>path.resolve(root,p);
    function logical(p) {
        p=abs(p);
        if(inside(compilerLib,p)) return 'runtime/typescript/'+slash(path.relative(compilerLib,p));
        const relative=slash(path.relative(root,p));
        if(inside(root,p) && !relative.split('/').includes('node_modules')) return 'workspace/'+(relative||'.root');
        return 'external/ecmascript/'+relative.split('/').map(x=>x==='..'?'%parent':encodeURIComponent(x)).join('/');
    }
    function readFile(p) {
        p=abs(p);
        if(captured.has(p)) return captured.get(p).text;
        if(failed.has(p)) return undefined;
        try {
            const bytes=fs.readFileSync(p);
            const raw=decoder.decode(bytes);
            const bom=raw.startsWith('\uFEFF')?3:0;
            const text=bom?raw.slice(1):raw;
            captured.set(p,{bytes,text,bom,sha256:hash(bytes)});
            return text;
        } catch(e) {
            if(e.code!=='ENOENT' && e.code!=='ENOTDIR' && e.code!=='EISDIR') {
                omitted.push({scope:logical(p),reason:'unreadable or non-UTF-8 compiler input'});
            }
            failed.add(p);
            return undefined;
        }
    }
    function walk() {
        const result=[];
        function visit(dir) {
            for(const e of fs.readdirSync(dir,{withFileTypes:true}).sort((a,b)=>cpCompare(a.name,b.name))) {
                const p=path.join(dir,e.name);
                if(e.isDirectory() && !ignored.has(e.name) && !excluded.has(p) && !fs.existsSync(path.join(p,'pyvenv.cfg'))) visit(p);
                else if(e.isFile() && (source(p)||['package.json','tsconfig.json','jsconfig.json'].includes(e.name))) result.push(p);
            }
        }
        visit(root); return result;
    }
    const initial=walk();
    const projects=new Map();
    // Freeze compiler resolution probes as well as reads. A newly installed
    // dependency or changed symlink must not create a mixed observation.
    const probes=new Map(), sys={...ts.sys,readFile,getCurrentDirectory:()=>root,onUnRecoverableConfigFileDiagnostic:d=>diagnostics.push(d)};
    for(const op of ['fileExists','directoryExists','getDirectories','readDirectory','realpath']) {
        if(!ts.sys[op]) continue;
        sys[op]=(...args)=>{
            const key=JSON.stringify([op,args]);
            let observed=probes.get(key);
            if(!observed) {
                const value=ts.sys[op](...args);
                observed={op,args,value};probes.set(key,observed);
            }
            return Array.isArray(observed.value)?[...observed.value]:observed.value;
        };
    }
    function config(p) {
        p=abs(p);
        if(projects.has(p)) return projects.get(p);
        if(!inside(root,p)) { omitted.push({scope:logical(p),reason:'project reference outside workspace'}); return null; }
        const entry={path:p,parsed:null,refs:[]}; projects.set(p,entry);
        const parsed=ts.getParsedCommandLineOfConfigFile(p,{},sys);
        if(!parsed) { omitted.push({scope:logical(p),reason:'compiler configuration unavailable'}); return entry; }
        entry.parsed=parsed;
        diagnostics.push(...parsed.errors);
        for(const dir of [parsed.options.outDir,parsed.options.declarationDir]) if(dir && inside(root,dir) && dir!==root) excluded.add(abs(dir));
        entry.refs=(parsed.projectReferences??[]).map(ref=>ts.resolveProjectReferencePath(ref)).sort(cpCompare).map(config).filter(Boolean);
        return entry;
    }
    for(const p of initial) if(/(?:^|[\\/])[tj]sconfig\.json$/.test(p)) config(p);
    const inventoryState=walk();
    const inventory=inventoryState.filter(source);
    for(const p of inventory) readFile(p);
    const manifests=inventoryState.filter(p=>path.basename(p)==='package.json').sort((a,b)=>b.length-a.length||cpCompare(a,b));
    for(const p of manifests) readFile(p);
    const packageOf=p=>manifests.find(m=>inside(path.dirname(m),p))??null;
    const packageSettings=scope=>Object.fromEntries(manifests.filter(m=>inside(scope,m)||inside(path.dirname(m),scope)).map(m=>{
        try { const j=JSON.parse(readFile(m));return [logical(m),{type:j.type??null,imports:j.imports??null,exports:j.exports??null}]; }
        catch { return [logical(m),null]; }
    }));
    const packageName=p=>{
        const m=packageOf(p);
        if(m) { try { return JSON.parse(readFile(m)).name||logical(path.dirname(m)); } catch {} }
        return logical(root);
    };
    // An explicit project controls its scope, including exclusions. Only otherwise
    // unconfigured package scopes receive a synthetic compiler environment.
    const groups=new Map();
    for(const p of inventory) {
        if([...projects.values()].some(e=>inside(path.dirname(e.path),p))) continue;
        const anchor=packageOf(p)??path.join(root,'package.json');
        if(!groups.has(anchor)) groups.set(anchor,[]);
        groups.get(anchor).push(p);
    }
    for(const [anchor,fileNames] of groups) projects.set(anchor,{
        path:anchor,refs:[],synthetic:true,parsed:{fileNames,options:{
            allowJs:true,checkJs:false,noEmit:true,target:ts.ScriptTarget.ESNext,
            module:ts.ModuleKind.NodeNext,moduleResolution:ts.ModuleResolutionKind.NodeNext,
            jsx:ts.JsxEmit.Preserve,resolveJsonModule:true,skipLibCheck:true
        },errors:[]}
    });
    const normalize=value=>{
        if(Array.isArray(value)) return value.map(normalize);
        if(value && typeof value==='object') return Object.fromEntries(Object.entries(value).filter(([k,v])=>k!=='configFile'&&v!==undefined).map(([k,v])=>[k,normalize(v)]));
        return typeof value==='string'&&path.isAbsolute(value)?logical(value):value;
    };
    function stable() {
        for(const [p,c] of captured) if(hash(fs.readFileSync(p))!==c.sha256) throw Error('Compiler input changed: '+logical(p));
        for(const p of failed) if(fs.existsSync(p)&&fs.statSync(p).isFile()&&!omitted.some(o=>o.scope===logical(p))) throw Error('Compiler input appeared: '+logical(p));
        for(const {op,args,value} of probes.values()) if(JSON.stringify(ts.sys[op](...args))!==JSON.stringify(value)) throw Error('Compiler resolution inputs changed during extraction: '+op);
        if(canonical(walk())!==canonical(inventoryState)) throw Error('Workspace inventory changed during extraction');
    }
    function program(entry) {
        const {options,fileNames,projectReferences}=entry.parsed;
        const host=ts.createCompilerHost(options,true);
        host.getCurrentDirectory=()=>root;
        host.readFile=readFile;
        for(const op of ['fileExists','directoryExists','getDirectories','readDirectory','realpath']) if(sys[op]) host[op]=sys[op];
        host.writeFile=()=>{throw Error('Frontend never emits compiler output');};
        host.useSourceOfProjectReferenceRedirect=()=>true;
        return ts.createProgram({rootNames:fileNames,options,projectReferences,host});
    }
    const ownership=new Map();
    const workspace=p=>{
        p=abs(p);if(ownership.has(p)) return ownership.get(p);
        let owned=inside(root,p)&&!slash(path.relative(root,p)).split('/').some(x=>ignored.has(x))&&![...excluded].some(d=>inside(d,p));
        if(owned) try { owned=inside(root,fs.realpathSync(p)); } catch {}
        ownership.set(p,owned);return owned;
    };
    const generated=p=>[...excluded].some(d=>inside(d,p))||slash(path.relative(root,p)).split('/').some(x=>['dist','build','out','target','.build','.next','.nuxt'].includes(x));
    return {root,logical,readFile,captured,inventory,projects,diagnostics,omitted,packageName,packageSettings,normalize,stable,program,workspace,generated};
}
