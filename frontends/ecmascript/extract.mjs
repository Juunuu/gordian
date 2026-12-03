import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { performance } from 'node:perf_hooks';
import ts from 'typescript';
import { canonical, id, hash, offsets, source, declaration, discover } from './project.mjs';

const sorted = values => [...values].sort();
const intern = (table, descriptor) => {
    const key=id(descriptor);
    if(!table.has(key)) table.set(key,{id:key,...descriptor});
    return key;
};
const named = n => n.name && (ts.isIdentifier(n.name)||ts.isPrivateIdentifier(n.name)||ts.isStringLiteralLike(n.name)||ts.isNumericLiteral(n.name)) ? n.name.text : null;
const entityNode = n => ts.isFunctionLike(n)||ts.isClassLike(n)||ts.isInterfaceDeclaration(n)||ts.isTypeAliasDeclaration(n)||ts.isEnumDeclaration(n)||ts.isEnumMember(n)||ts.isVariableDeclaration(n)||ts.isParameter(n)||ts.isPropertyDeclaration(n)||ts.isPropertySignature(n)||ts.isPropertyAssignment(n)||ts.isShorthandPropertyAssignment(n)||ts.isBindingElement(n)||ts.isModuleDeclaration(n)||ts.isTypeParameterDeclaration(n)||ts.isImportSpecifier(n)||ts.isImportClause(n)||ts.isNamespaceImport(n)||ts.isImportEqualsDeclaration(n);
const kind = n => ts.SyntaxKind[n.kind];
const message = d => ts.flattenDiagnosticMessageText(d.messageText,'\n');
const isType = n => ts.isPartOfTypeNode(n);
const nullsite = null;

export function extract(root, output) {
    const start=performance.now(), p=discover(root);
    const contexts=new Map(), files=new Map(), entities=new Map(), relationships=new Map();
    const physical=new Map(), membership=new Map(), sourceOffsets=new WeakMap(), coverage=[], diagnosticSites=[], counters={};
    const bump=k=>counters[k]=(counters[k]??0)+1;
    const limitations=[
        'Static compiler observations, not runtime traces; mutable bindings, structural typing, reflection and dynamic dispatch can change runtime targets.',
        'Dependency declarations and generated or excluded implementation are not workspace implementation; no application, configuration or build scripts execute.',
        'Unconfigured package scopes use NodeNext resolution, ESNext, allowJs, checkJs disabled and JSX preserve; bundler-specific resolution is not assumed.',
        'Compiler diagnostics and indirect/unresolved relationships qualify coverage; implicit operations, runtime registration, JSDoc-only occurrences and data-dependent module loading are not exhaustively observed.'
    ];
    function file(name) {
        const abs=path.resolve(root,name);
        if(physical.has(abs)) return physical.get(abs);
        const logical=p.logical(abs), workspace=source(abs)&&p.workspace(abs);
        const scope=workspace?'workspace':logical.startsWith('runtime/')?'runtime':logical.startsWith('external/')?'external':'other';
        if(workspace) p.readFile(abs);
        const c=p.captured.get(abs), available=workspace&&!!c;
        const row={id:id(logical),path:logical,language:/\.[cm]?tsx?$/i.test(abs)?'typescript':'javascript',encoding:'utf-8',
            scope,workspace,generated:p.generated(abs),available,sha256:available?c.sha256:null,bytes:available?c.bytes.length:null,
            inventoried:inventory.has(abs),active_contexts:[],referenced:false,roles:declaration(abs)?{declaration:['compiler declaration source']}:{},
        };
        if(files.has(row.id)) throw Error('Logical source collision: '+logical);
        files.set(row.id,row);physical.set(abs,row);
        return row;
    }
    const inventory=new Set(p.inventory);
    for(const f of inventory) file(f);
    function site(sf,node=null) {
        const f=file(sf.fileName);
        if(!node) return {file:f.id,bytes:null};
        let map=sourceOffsets.get(sf);
        if(!map) {
            const c=p.captured.get(path.resolve(root,sf.fileName));
            if(c && c.text!==sf.text) throw Error('Compiler source differs from captured input: '+f.path);
            map=offsets(sf.text,c?.bom??0);
            sourceOffsets.set(sf,map);
        }
        const a=node.getStart(sf), b=node.getEnd();
        return {file:f.id,bytes:[map[a],map[b]]};
    }
    const contextByProject=new Map(), visiting=new Set();
    function context(entry) {
        if(contextByProject.has(entry)) return contextByProject.get(entry);
        if(!entry.parsed) return null;
        if(visiting.has(entry)) throw Error('Cyclic project references: '+p.logical(entry.path));
        visiting.add(entry);
        const deps=entry.refs.map(ref=>[p.logical(ref.path),context(ref)]).filter(([,c])=>c!==null);
        const anchor=p.logical(entry.path), pkg=p.packageName(entry.path);
        const packageSettings=p.packageSettings(path.dirname(entry.path));
        const ctx=intern(contexts,{producer:'ecmascript',root:anchor,package:pkg,member:true,label:pkg+' / '+anchor,
            anchor:{project:anchor,mode:entry.synthetic?'inferred':'configured'},
            configuration:{options:p.normalize(entry.parsed.options),package:packageSettings,caseSensitive:ts.sys.useCaseSensitiveFileNames},
            deps});
        visiting.delete(entry);contextByProject.set(entry,ctx);
        return ctx;
    }
    for(const entry of p.projects.values()) context(entry);
    function diagnostic(d,ctx) {
        bump('compiler_diagnostics');
        const text=message(d).replaceAll(root,'workspace');
        if(d.file && d.start!==undefined && p.workspace(path.resolve(root,d.file.fileName))) {
            const sf=d.file;
            const loc=site(sf,{getStart:()=>d.start,getEnd:()=>d.start+(d.length??0)});
            diagnosticSites.push({context:ctx,module:null,site:loc,code:d.code,category:ts.DiagnosticCategory[d.category],message:text});
        }
        const k='TS'+d.code; bump(k);
    }
    for(const d of p.diagnostics) diagnostic(d,null);
    for(const entry of p.projects.values()) {
        const ctx=context(entry);
        if(!ctx) continue;
        const program=p.program(entry), checker=program.getTypeChecker(), entityByNode=new WeakMap();
        const rows=new Map();
        function entity(n) {
            if(!n||ts.isSourceFile(n)) return null;
            if(entityByNode.has(n)) return entityByNode.get(n);
            const sf=n.getSourceFile();
            if(!sf) return null;
            const name=named(n)??(ts.isConstructorDeclaration(n)?'constructor':null)??((ts.isArrowFunction(n)||ts.isFunctionExpression(n))&&n.parent.initializer===n?named(n.parent):null);
            const ancestors=[];
            for(let a=n.parent;a&&!ts.isSourceFile(a);a=a.parent) if(entityNode(a)) ancestors.unshift(named(a));
            const qualified=name!==null&&ancestors.every(a=>a!==null)?[...ancestors,name].join('::'):null;
            const ident=intern(entities,{context:ctx,module:null,kind:kind(n),name,qualified,source:site(sf,n)});
            entityByNode.set(n,ident);return ident;
        }
        function unalias(symbol) {
            if(symbol && symbol.flags&ts.SymbolFlags.Alias) {
                const resolved=checker.getAliasedSymbol(symbol);
                return resolved?.declarations?.length?resolved:undefined;
            }
            return symbol;
        }
        const declarations=symbol=>unalias(symbol)?.declarations??[];
        function owner(n) {
            for(let a=n.parent;a&&!ts.isSourceFile(a);a=a.parent) if(entityNode(a)) return entity(a);
            return null;
        }
        function relation(n,native,facets,resolution,decl=null,alternate=[],targetFile=null,boundary=null) {
            const sf=n.getSourceFile(), loc=site(sf,n);
            const target=decl&&!ts.isSourceFile(decl)?entity(decl):null;
            const dest=target?entities.get(target).source:decl?site(decl.getSourceFile(),ts.isSourceFile(decl)?null:decl):targetFile?{file:file(targetFile).id,bytes:null}:nullsite;
            const evidence={};
            if(alternate.length) evidence.locations=Object.fromEntries(alternate.filter(d=>d!==decl).map((d,i)=>['declaration_'+i,site(d.getSourceFile(),ts.isSourceFile(d)?null:d)]));
            if(boundary) {
                evidence.metadata={boundary_candidate:boundary.fact};
                if(boundary.argument) (evidence.locations??={}).boundary_argument=site(sf,boundary.argument);
                if(boundary.binding) (evidence.locations??={}).boundary_binding=site(boundary.binding.getSourceFile(),boundary.binding);
            }
            const row={kind:native,facets,context:ctx,owner:owner(n),target,site:loc,target_site:target?null:dest,from_file:loc.file,to_file:dest?.file??null,resolution,evidence};
            intern(relationships,row);
            files.get(loc.file).referenced=true;
            if(dest) files.get(dest.file).referenced=true;
            for(const loc of Object.values(evidence.locations??{})) files.get(loc.file).referenced=true;
            const c=rows.get(loc.file);
            if(c) { c.considered++;if(resolution==='unresolved') c.unresolved++; }
        }
        function symbolRelation(n, symbol, native, facets, contract=false) {
            const ds=declarations(symbol);
            if(ds.length===1) relation(n,native,facets,contract||declaration(ds[0].getSourceFile().fileName)?'contract':'resolved',ds[0]);
            else if(ds.length>1) {
                const paths=new Set(ds.map(d=>d.getSourceFile().fileName));
                relation(n,native,facets,'contract',null,ds,paths.size===1?[...paths][0]:null);
            }
            else relation(n,native,facets,'unresolved');
        }
        function moduleRelation(n,spec,native) {
            if(!spec || !ts.isStringLiteralLike(spec)) { relation(n,native,['api'],'indirect');return; }
            const ds=declarations(checker.getSymbolAtLocation(spec));
            if(ds.length===1) { relation(spec,native,['api'],declaration(ds[0].getSourceFile().fileName)?'contract':'resolved',ds[0]);return; }
            if(ds.length>1) { const paths=new Set(ds.map(d=>d.getSourceFile().fileName));relation(spec,native,['api'],'contract',null,ds,paths.size===1?[...paths][0]:null);return; }
            const result=program.getResolvedModuleFromModuleSpecifier(spec,spec.getSourceFile())?.resolvedModule;
            if(result) relation(spec,native,['api'],declaration(result.resolvedFileName)?'contract':'resolved',null,[],result.resolvedFileName);
            else relation(spec,native,['api'],'unresolved');
        }
        function requireCall(n) {
            if(!ts.isCallExpression(n)||!ts.isIdentifier(n.expression)||n.expression.text!=='require') return false;
            const ds=declarations(checker.getSymbolAtLocation(n.expression));
            if(ds.length && ds.some(d=>!/[\\/]@types[\\/]node[\\/]/.test(d.getSourceFile().fileName))) return false;
            const sf=n.getSourceFile();
            return ds.length>0||!!sf.commonJsModuleIndicator||/\.[cm]?[jt]s$/.test(sf.fileName)&&sf.impliedNodeFormat===ts.ModuleKind.CommonJS;
        }
        function globalInvoke(n) {
            // Exact global API chain, not a locally shadowed globalThis.
            for(const name of ['invoke','core','__TAURI__']) {
                if(!ts.isPropertyAccessExpression(n)||n.name.text!==name) return false;
                n=n.expression;
            }
            if(!ts.isIdentifier(n)||n.text!=='globalThis') return false;
            const s=checker.getSymbolAtLocation(n);
            return !!s && s.getName()==='globalThis' && !(s.declarations?.length);
        }
        function tauriBoundary(n,ds,d) {
            if(!ts.isCallExpression(n)) return null;
            let binding=null, bindingNode=null;
            // The actual compiler-resolved package declaration must identify
            // invoke; a local declaration with that spelling is insufficient.
            const decls=[...new Set([...ds,...(d?[d]:[])])];
            const packageInvoke=x=>named(x)==='invoke' &&
                /(?:^|[\\/])node_modules[\\/]@tauri-apps[\\/]api[\\/](?:core|tauri)\.(?:d\.)?[cm]?[jt]s$/.test(x.getSourceFile().fileName);
            if(decls.length && decls.every(packageInvoke)) binding='package';
            else if(globalInvoke(n.expression)) binding='global';
            else if(ds.length===1 && ts.isParameter(ds[0]) && ds[0].initializer && globalInvoke(ds[0].initializer)) {
                // Injectable default contract, not proof of the runtime value.
                binding='global-default';bindingNode=ds[0].initializer;
            }
            if(!binding) return null;
            const arg=n.arguments[0];
            return {fact:{mechanism:'tauri.command',selector:arg&&ts.isStringLiteralLike(arg)?arg.text:null,binding},
                argument:arg??null,binding:bindingNode};
        }
        function call(n) {
            const expression=n.expression;
            if(ts.isCallExpression(n)&&expression.kind===ts.SyntaxKind.ImportKeyword) return moduleRelation(n,n.arguments[0],'dynamic_import');
            if(requireCall(n)) return moduleRelation(n,n.arguments[0],'commonjs_require');
            const native=ts.isNewExpression(n)?'construct':ts.isPropertyAccessExpression(expression)||ts.isElementAccessExpression(expression)?'method_call':'call';
            const signature=checker.getResolvedSignature(n), d=signature?.getDeclaration();
            const symbol=checker.getSymbolAtLocation(ts.isPropertyAccessExpression(expression)?expression.name:expression);
            const ds=declarations(symbol);
            const boundary=tauriBoundary(n,ds,d);
            // Signature evidence is not proof of the concrete implementation.
            // Only a unique directly named function definition supplies a static call target.
            const direct=!!d&&ts.isIdentifier(expression)&&ts.isFunctionDeclaration(d)&&!!d.body&&ds.length===1&&ds[0]===d;
            if(d?.getSourceFile()) relation(n,native,['behaviour'],direct?'resolved':'contract',d,ds,null,boundary);
            else if(ds.length===1&&ts.isClassLike(ds[0])&&ts.isNewExpression(n)) relation(n,native,['behaviour'],'contract',ds[0]);
            else relation(n,native,['behaviour'],ts.isIdentifier(expression)&&!symbol?'unresolved':'indirect',null,ds,null,boundary);
        }
        function visit(n) {
            if(entityNode(n)) entity(n);
            if(ts.isImportDeclaration(n)) moduleRelation(n,n.moduleSpecifier,'import');
            else if(ts.isExportDeclaration(n)&&n.moduleSpecifier) moduleRelation(n,n.moduleSpecifier,'reexport');
            else if(ts.isExportSpecifier(n)&&!n.parent.parent.moduleSpecifier) symbolRelation(n,checker.getExportSpecifierLocalTargetSymbol(n),'reexport',['api']);
            else if(ts.isExportAssignment(n)&&(ts.isIdentifier(n.expression)||ts.isPropertyAccessExpression(n.expression))) symbolRelation(n,checker.getSymbolAtLocation(ts.isPropertyAccessExpression(n.expression)?n.expression.name:n.expression),'export_assignment',['api']);
            else if(ts.isImportEqualsDeclaration(n)&&ts.isExternalModuleReference(n.moduleReference)) moduleRelation(n,n.moduleReference.expression,'commonjs_import');
            else if(ts.isImportTypeNode(n)&&ts.isLiteralTypeNode(n.argument)) moduleRelation(n,n.argument.literal,'type_import');
            else if(ts.isCallExpression(n)||ts.isNewExpression(n)) call(n);
            else if(ts.isShorthandPropertyAssignment(n)) symbolRelation(n.name,checker.getShorthandAssignmentValueSymbol(n),'symbol_reference',[]);
            else if(ts.isPropertyAccessExpression(n)) symbolRelation(n.name,checker.getSymbolAtLocation(n.name),isType(n)?'type_reference':'property_access',isType(n)?['structure']:['behaviour'],true);
            else if(ts.isElementAccessExpression(n)) {
                const arg=n.argumentExpression;
                if(arg&&(ts.isStringLiteralLike(arg)||ts.isNumericLiteral(arg))) symbolRelation(arg,checker.getPropertyOfType(checker.getTypeAtLocation(n.expression),arg.text),'property_access',['behaviour'],true);
                else relation(n,'computed_property_access',['behaviour'],'indirect');
            } else if(ts.isExpressionWithTypeArguments(n)&&ts.isHeritageClause(n.parent)) {
                const native=n.parent.token===ts.SyntaxKind.ImplementsKeyword?'implements':'extends';
                symbolRelation(n,checker.getSymbolAtLocation(n.expression),native,['structure'],true);
            } else if(ts.isIdentifier(n)&&!ts.isDeclarationName(n)&&!ts.isImportSpecifier(n.parent)&&!ts.isExportSpecifier(n.parent)&&!ts.isImportClause(n.parent)&&!ts.isNamespaceImport(n.parent)&&!(ts.isPropertyAccessExpression(n.parent)&&n.parent.name===n)&&!((ts.isCallExpression(n.parent)||ts.isNewExpression(n.parent))&&n.parent.expression===n)&&!(ts.isExpressionWithTypeArguments(n.parent)&&n.parent.expression===n)) {
                const symbol=checker.getSymbolAtLocation(n);
                const type=isType(n);
                const callable=!type&&symbol&&checker.getTypeAtLocation(n).getCallSignatures().length>0;
                symbolRelation(n,symbol,type?'type_reference':callable?'callable_reference':'symbol_reference',type?['structure']:callable?['behaviour']:[],!!callable);
            }
            ts.forEachChild(n,visit);
        }
        const programSources=program.getSourceFiles();
        for(const sf of programSources) {
            const abs=path.resolve(root,sf.fileName);
            if(!membership.has(abs)) membership.set(abs,new Set());
            membership.get(abs).add(ctx);
        }
        const active=programSources.filter(sf=>source(sf.fileName)&&p.workspace(path.resolve(root,sf.fileName)));
        for(const sf of active) {
            const f=file(sf.fileName);
            rows.set(f.id,{context:ctx,module:null,site:site(sf),considered:0,unresolved:0,diagnostic_count:0});
        }
        for(const d of [...program.getOptionsDiagnostics(),...program.getGlobalDiagnostics()]) diagnostic(d,ctx);
        for(const sf of active) {
            const row=rows.get(file(sf.fileName).id);
            const ds=[...program.getSyntacticDiagnostics(sf),...program.getSemanticDiagnostics(sf)];
            for(const d of ds) diagnostic(d,ctx);
            row.diagnostic_count=ds.length;
            visit(sf);
        }
        coverage.push(...rows.values());
    }
    for(const [abs,f] of physical) {
        f.active_contexts=sorted(membership.get(abs)??[]);
        if(f.workspace&&!f.available) p.omitted.push({scope:f.path,reason:'workspace source unavailable'});
    }
    const rels=[...relationships.values()];
    const table=m=>[...m.values()].sort((a,b)=>a.id.localeCompare(b.id));
    const query=(...args)=>{try{return execFileSync('git',['--no-optional-locks','-c','core.fsmonitor=false','-C',root,...args],{encoding:'utf8',stdio:['ignore','pipe','ignore']}).trim();}catch{return null;}};
    const revision=query('rev-parse','HEAD'), dirty=revision?query('status','--porcelain','--untracked-files=normal','--ignore-submodules=all'):null;
    const inputs=Object.fromEntries([...p.captured].map(([f,c])=>[p.logical(f),c.sha256]));
    const snapshot={schema:3,producers:{ecmascript:{version:'0.1.0',compatibility:{compiler:ts.version,normalizer:1,boundary_facts:{'tauri.command':1},implementation:hash(fs.readFileSync(new URL('./extract.mjs',import.meta.url))),discovery:hash(fs.readFileSync(new URL('./project.mjs',import.meta.url))),nodeMajor:Number(process.versions.node.split('.')[0])}}},
        selection:{projectDiscovery:'configured-or-inferred-package',typescript:ts.version},
        status:p.omitted.length||counters.compiler_diagnostics?'degraded_static':'partial_static',limitations,
        coverage:{resolution_unresolved:rels.filter(r=>r.resolution==='unresolved').length,reference_sites_unresolved:rels.filter(r=>r.resolution==='unresolved').length,
            origin_without_source:0,destination_without_source:rels.filter(r=>!r.to_file).length},
        diagnostics:counters,omitted_units:p.omitted,file_coverage:coverage,diagnostic_sites:diagnosticSites,
        contexts:table(contexts),modules:[],files:table(files),entities:table(entities),relationships:table(relationships),
        provenance:{revision,dirty:dirty===null?null:!!dirty,inputs}};
    p.stable();
    fs.mkdirSync(output);fs.mkdirSync(path.join(output,'sources'));
    for(const [abs,f] of physical) if(f.workspace&&f.available) fs.writeFileSync(path.join(output,'sources',f.id),p.captured.get(abs).bytes,{flag:'wx'});
    fs.writeFileSync(path.join(output,'snapshot.json'),canonical(snapshot)+'\n',{flag:'wx'});
    p.stable();
    fs.writeFileSync(path.join(output,'run.json'),JSON.stringify({total_seconds:(performance.now()-start)/1000,peak_self_rss_kib:process.resourceUsage().maxRSS})+'\n',{flag:'wx'});
    console.error('ECMAScript: '+contexts.size+' contexts, '+files.size+' sources, '+relationships.size+' observations');
}

if(process.argv.length!==4) throw Error('Use extract.py WORKSPACE --output PATH');
extract(process.argv[2],process.argv[3]);
