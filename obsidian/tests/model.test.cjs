const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const { performance } = require('node:perf_hooks');
const { ArtifactStore, validateOverview, validateComparison, pairKey } = require(path.join(process.env.COMPILED, 'artifacts.js'));
const { buildCut, buildDelta, groupKey, palette, isExpanded } = require(path.join(process.env.COMPILED, 'atlas.js'));
const { handoff, comparisonHandoff, quote } = require(path.join(process.env.COMPILED, 'handoff.js'));
const M = require(path.join(process.env.COMPILED, 'metrics.js'));
const fixture = process.env.FIXTURE;
function reader(name, mutate) { const root = path.join(fixture, name, 'gordian'); let reads = 0, bytes = 0; return { get reads() { return reads; }, get bytes() { return bytes; }, async read(p, max) { let b = await fs.readFile(path.join(root, p)); if (mutate) b = mutate(p, b); assert.ok(b.length <= max); reads++; bytes += b.length; return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength); } }; }
const state = o => ({ level: o.level, manual: new Map(), auto: new Set(), roles: new Set(o.files.flatMap(f => Object.keys(f.roles))), includeInactive: true, scope: null, boundaryOnly: false, size: 'uniform', allFiles: false });
async function open(name) { const r = reader(name), s = await ArtifactStore.open(r), o = await s.observation('after'); return { r, s, o }; }
const conserved = (a, total) => assert.equal(a.edges.reduce((n, e) => n + e.pairs.length, 0) + a.internal + a.hidden, total);

test('read only catalog and overview at startup; exact lazy evidence and captured source', async () => {
    const { r, s, o } = await open('current');
    assert.equal(r.reads, 3);
    for (const p of o.facts.pairs) { const rows = await o.page(`pair:${p.source}:${p.target}`, 0, 'relationships'); assert.equal(rows.length, p.count); assert.ok(rows.every(x => x.from_file === p.source && x.to_file === p.target && p.kinds.includes(x.kind))); }
    const f = o.facts.files.find(x => x.entities > 0);
    assert.equal((await o.page('symbols:' + f.id, 0, 'entities')).length, f.entities);
    assert.ok((await o.source(f)).includes('fn f()'));
    s.close();
    await assert.rejects(() => o.page('symbols:' + f.id, 0, 'entities'), /closed/);
});
test('reject altered catalog and lazy altered block', async () => {
    await assert.rejects(() => ArtifactStore.open(reader('current', (p, b) => { if (p === 'catalog.json') b[10] ^= 1; return b; })), /hash mismatch/);
    const s = await ArtifactStore.open(reader('current', (p, b) => { if (p.includes('/records/relationships/')) b[10] ^= 1; return b; }));
    const o = await s.observation('after'), p = o.facts.pairs[0];
    await assert.rejects(() => o.page(`pair:${p.source}:${p.target}`, 0, 'relationships'), /integrity mismatch/);
    s.close();
});
test('reject mixed snapshot, overlapping partition, false isolation and duplicated pairs', async () => {
    const { s, o } = await open('current'), d = o.descriptor;
    let x = structuredClone(o.facts); x.snapshot_fingerprint = '0'.repeat(64); assert.throws(() => validateOverview(x, d), /association/);
    x = structuredClone(o.facts); x.pairs.push(x.pairs[0]); assert.throws(() => validateOverview(x, d), /directed pair/);
    x = structuredClone(o.facts); x.files[0].isolated = !x.files[0].isolated; assert.throws(() => validateOverview(x, d), /status/);
    x = structuredClone(o.facts); x.levels[0][0].members.push(x.levels[0][0].members[0]); assert.throws(() => validateOverview(x, d), /membership/);
    s.close();
});
test('every display cut (explicit, semantic and full expansion) conserves each directed pair exactly once', async () => {
    for (const name of ['current', 'large-vault']) {
        const { s, o } = await open(name), f = o.facts;
        for (let round = 0; round < 12; round++) {
            const st = state(f);
            for (const [l, groups] of f.levels.entries()) for (const g of groups) { if ((round + g.members.length + l) % 3 === 0) st.manual.set(groupKey(l, g.id), true); if ((round + g.members.length) % 5 === 1) st.auto.add(groupKey(l, g.id)); }
            st.includeInactive = round % 2 === 0; st.allFiles = round % 4 === 0; st.size = round % 2 ? 'lines' : 'uniform';
            const a = buildCut(f, st);
            const flat = a.nodes.flatMap(n => n.members);
            assert.equal(flat.length, new Set(flat).size, 'a file has exactly one representative');
            conserved(a, f.pairs.length);
            assert.equal(new Set(a.edges.flatMap(e => e.pairs.map(r => pairKey(r.pair.source, r.pair.target)))).size, a.edges.reduce((n, e) => n + e.pairs.length, 0));
            for (const e of a.edges) assert.equal(e.evidence, e.pairs.reduce((n, p) => n + p.pair.count, 0));
            for (const g of a.groups) assert.ok(g.members.every(m => a.nodes.some(n => n.members.includes(m))), 'expanded group members are visible');
            assert.ok(a.nodes.every(n => n.size > 0 && Number.isFinite(n.size)));
        }
        s.close();
    }
});
test('community colours are deterministic, follow identity and are distinct for the largest communities', async () => {
    const { s, o } = await open('large-vault'), f = o.facts;
    const p = palette(f, f.level), q = palette(structuredClone(f), f.level);
    assert.deepEqual([...p], [...q]);
    const hues = [...p.values()].slice(0, 8).map(x => x.hue);
    for (let i = 0; i < hues.length; i++) for (let j = i + 1; j < hues.length; j++) { const d = Math.abs(hues[i] - hues[j]) % 360; assert.ok(Math.min(d, 360 - d) > 15, 'top hues separated'); }
    const a = buildCut(f, state(f));
    for (const n of a.nodes) if (n.kind === 'community') assert.equal(n.colour, p.get(n.id)?.colour ?? '#9aa7c0');
    s.close();
});
test('dashboard metrics agree with independent Core community measurements', async () => {
    for (const name of ['current', 'large-vault']) {
        const { s, o } = await open(name), f = o.facts;
        for (const [level, groups] of f.levels.entries()) for (const g of groups) {
            const c = M.communitySummary(o, g, level);
            assert.equal(c.internal, g.metrics.internal_directed, 'internal');
            assert.equal(c.incoming, g.metrics.incoming_directed, 'incoming');
            assert.equal(c.outgoing, g.metrics.outgoing_directed, 'outgoing');
            assert.equal(c.neighbours.reduce((n, x) => n + x.inPairs, 0), c.incoming);
            assert.equal(c.neighbours.reduce((n, x) => n + x.outPairs, 0), c.outgoing);
            assert.ok(c.neighbours.every(x => x.id !== g.id));
            if (g.metrics.source_lines !== undefined && c.unavailableLines === 0) assert.equal(c.lines, g.metrics.source_lines);
            const rec = await o.record('communities', g.key);
            assert.equal(c.internalEvidence, rec.dependencies.internal.evidence_count);
            assert.equal(c.inEvidence, rec.dependencies.incoming.evidence_count);
            assert.equal(c.outEvidence, rec.dependencies.outgoing.evidence_count);
        }
        for (const file of f.files.slice(0, 80)) {
            const x = M.fileSummary(o, file.id, f.level), inc = f.pairs.filter(p => p.target === file.id), out = f.pairs.filter(p => p.source === file.id);
            assert.equal(x.incoming.length, inc.length); assert.equal(x.outgoing.length, out.length);
            assert.equal(x.inEvidence, inc.reduce((n, p) => n + p.count, 0));
            assert.equal(x.byCommunity.reduce((n, c) => n + c.inPairs + c.outPairs, 0), inc.length + out.length);
            assert.equal(x.ranked.length, inc.length + out.length);
            for (const k of x.kinds) assert.equal(k.dependencies, [...inc, ...out].filter(p => p.kinds.includes(k.kind)).length);
        }
        const w = M.workspaceSummary(o, f.level);
        assert.equal(w.dependencies, f.pairs.length); assert.equal(w.files, f.files.length);
        s.close();
    }
});
test('missing measurements stay unavailable rather than zero', () => {
    const facts = { facts: { files: [], pairs: [], levels: [[]] }, files: new Map([['a', { id: 'a', path: 'x/a.rs', lines: null, bytes: null, roles: { implementation: [] }, modules: [], active_contexts: [] }]]), incoming: new Map(), outgoing: new Map(), contexts: new Map() };
    const c = M.communitySummary(facts, { id: 'c', label: 'c', members: ['a'], key: 'k', metrics: {} }, 0);
    assert.equal(c.lines, null); assert.equal(c.bytes, null); assert.equal(c.unavailableLines, 1);
});
test('history uses correspondence, exact statuses and separate fixed scope', async () => {
    const { s, o: a } = await open('history');
    const b = await s.observation('before');
    const c = await s.comparison(0, b, a), fixed = await s.comparison(1, b, a);
    assert.equal(c.scope.kind, 'workspace'); assert.equal(fixed.scope.kind, 'file');
    for (const comparison of [c, fixed]) {
        const retained = comparison.dependencies.find(row => row.status === 'retained');
        assert.deepEqual(Object.keys(retained).sort(), ['after', 'before', 'status']);
        assert.ok(b.pairs.has(pairKey(...retained.before))); assert.ok(a.pairs.has(pairKey(...retained.after)));
        const absent = comparison.dependencies.find(row => row.status === 'no-longer-observed');
        assert.equal(absent.after, null); assert.ok(absent.limitations.includes('global coverage changed'));
        assert.ok(comparison.compatibility.limitations.length); assert.ok(b.pairs.has(pairKey(...absent.before)));
        for (const side of ['before', 'after']) { const bad = structuredClone(comparison); bad.dependencies.find(row => row.status === 'retained')[side][0] = '0'.repeat(64); assert.throws(() => validateComparison(bad, b, a, comparison.comparison_id), /differs/); }
    }
    const d = buildDelta(b.facts, a.facts, c, state(a.facts), new Set(fixed.scope.before), new Set(fixed.scope.after));
    assert.equal(d.total, b.facts.pairs.length + a.facts.pairs.length);
    assert.equal(d.edges.reduce((n, e) => n + e.pairs.length, 0) + d.hidden, d.total);
    assert.ok(d.edges.some(e => e.status === 'no-longer-observed'));
    assert.ok(d.nodes.every(n => n.side === (n.ghost ? 'before' : 'after')), 'ghosts use baseline coordinates; matched files use candidate');
    const text = comparisonHandoff(fixed, s.generation);
    assert.ok(text.includes(fixed.comparison_id) && text.includes(fixed.before_snapshot) && text.includes('--file') && text.includes('--max-bytes 4096'));
    s.close();
});
test('agent reference identifies the request and exact provenance concisely', async () => {
    const { s, o } = await open('current'), f = o.facts.files[0];
    const text = handoff(o.facts, 'after', s.generation, { kind: 'file', id: f.id, members: [f.id], label: f.path }, undefined, o.descriptor.overview);
    for (const needle of [o.facts.snapshot_fingerprint, o.facts.analysis_id, f.id, s.generation, '--max-bytes 2048', 'Reference only', 'Gordian skill']) assert.ok(text.includes(needle), needle);
    assert.ok(text.split('\n').length <= 14, 'reference stays short');
    assert.ok(!/\n\n\n/.test(text));
    const g = o.facts.levels[o.facts.level][0], ct = handoff(o.facts, 'after', s.generation, { kind: 'community', id: g.id, members: g.members, level: o.facts.level, label: g.label });
    assert.ok(ct.includes(`--community '${g.id}'`) && ct.includes(`--level ${o.facts.level}`));
    assert.equal(quote("a'b"), "'a'\\''b'");
    s.close();
});
test('large synthetic export and repeated mixed cuts', async () => {
    const start = performance.now(), { r, s, o } = await open('large-vault'), load = performance.now() - start;
    assert.equal(o.facts.files.length, 500); assert.equal(o.facts.pairs.length, 2600); assert.equal(r.reads, 3);
    const st = state(o.facts), t = performance.now();
    for (let n = 0; n < 30; n++) { st.allFiles = n % 2 === 0; conserved(buildCut(o.facts, st), 2600); }
    const cut = (performance.now() - t) / 30;
    console.log(JSON.stringify({ fixture: '500-file/2600-pair', startupBytes: r.bytes, loadMilliseconds: Math.round(load), meanCutMilliseconds: +cut.toFixed(2), heapBytes: process.memoryUsage().heapUsed }));
    s.close();
});
if (process.env.LAYOUT === '1') {
    const { compute, Physics } = require(path.join(process.env.COMPILED, 'physics.js'));
    const { layoutInput } = require(path.join(process.env.COMPILED, 'layout.js'));
    test('layout model: deterministic, finite, anchored, separated communities and an ordered isolate belt', async () => {
        for (const name of ['large-vault', 'current']) {
            const { s, o } = await open(name), input = layoutInput(o.facts), t = performance.now(), p = compute(input), ms = performance.now() - t;
            assert.deepEqual(p, compute(input));
            assert.equal(Object.keys(p).length, o.facts.files.length);
            assert.ok(Object.values(p).every(v => v.length === 3 && v.every(Number.isFinite)));
            const owner = new Map(); o.facts.levels[o.facts.level].forEach((g, i) => g.members.forEach(m => owner.set(m, i)));
            const body = o.facts.files.filter(f => !f.isolated).map(f => f.id), d = (a, b) => Math.hypot(p[a][0] - p[b][0], p[a][1] - p[b][1], p[a][2] - p[b][2]);
            let intra = 0, ni = 0, inter = 0, nx = 0;
            for (let i = 0; i < body.length; i++) for (let j = i + 1; j < body.length; j++) { const x = d(body[i], body[j]); if (owner.get(body[i]) === owner.get(body[j])) { intra += x; ni++; } else { inter += x; nx++; } }
            if (ni && nx) assert.ok(intra / ni < .5 * (inter / nx), `communities cohere (${(intra / ni).toFixed(1)} vs ${(inter / nx).toFixed(1)})`);
            const bodyR = Math.max(...body.map(i => Math.hypot(p[i][0], p[i][1])));
            for (const f of o.facts.files.filter(x => x.isolated)) assert.ok(Math.hypot(p[f.id][0], p[f.id][1]) > bodyR, 'isolated files sit outside the architecture');
            const thin = Math.max(...body.map(i => Math.abs(p[i][2]))) < .35 * Math.max(bodyR, 1);
            assert.ok(thin, 'layout is a thin disc so 2D and 3D share a reading');
            const anchors = Object.fromEntries(Object.entries(p).slice(0, Math.floor(o.facts.files.length * .9)));
            const moved = compute({ ...input, anchors });
            for (const [id, v] of Object.entries(anchors)) assert.deepEqual(moved[id], v);
            console.log(JSON.stringify({ fixture: name, layoutMilliseconds: Math.round(ms), intra: +(intra / ni).toFixed(1), inter: +(inter / nx).toFixed(1) }));
            s.close();
        }
    });
    test('interactive physics starts asleep, follows a drag exactly and settles back to sleep', async () => {
        const { s, o } = await open('large-vault'), input = layoutInput(o.facts), p = compute(input), ph = new Physics(input, p);
        assert.equal(ph.awake, false); assert.equal(ph.step(), false, 'navigation/selection never needs ticks');
        const before = ph.position(3).slice(), held = [3, 4];
        const starts = held.map(f => ph.position(f));
        ph.hold(held, f => { const s0 = starts[held.indexOf(f)]; return [s0[0] + 40, s0[1] - 25, s0[2]]; });
        assert.equal(ph.awake, false);
        for (let i = 0; i < 20; i++) assert.equal(ph.step(), false, 'dragging never ticks the workspace');
        assert.deepEqual(ph.position(3).map(v => +v.toFixed(3)), [before[0] + 40, before[1] - 25, before[2]].map(v => +Math.fround(v).toFixed(3)), 'held file stays under the pointer');
        ph.release();
        assert.equal(ph.awake, true);
        let steps = 0; while (ph.awake && steps < 500) { ph.step(); steps++; }
        assert.equal(ph.awake, false, 'returns to sleep');
        for (let i = 0; i < ph.ids.length * 3; i++) assert.ok(Number.isFinite(ph.xyz[i]));
        console.log(JSON.stringify({ settleSteps: steps }));
        s.close();
    });
}

test('explicit expansion and collapse take precedence over semantic zoom', () => {
    const st = { allFiles: false, manual: new Map(), auto: new Set(['a']) };
    assert.equal(isExpanded(st, 'a'), true);
    st.manual.set('a', false); assert.equal(isExpanded(st, 'a'), false);
    st.manual.set('b', true); assert.equal(isExpanded(st, 'b'), true);
});
test('semantic disclosure opens compact or broad groups before oversized cores, and reverses with hysteresis', () => {
    const { semanticCut, communityCap, coreRadiusPx, sameCut } = require(path.join(process.env.COMPILED, 'semantic-zoom.js'));
    const screen = (key, parent, core, extent = 0, onScreen = true) => ({key,parent,core,extent,onScreen});
    const manual = new Map(), empty = new Set(), h = 800;
    assert.deepEqual(semanticCut([screen('a',null,8)],empty,manual,h),empty);
    const opened = semanticCut([screen('a',null,32), screen('child','a',32), screen('far',null,100,100,false)],empty,manual,h);
    assert.deepEqual(opened,new Set(['a','child']));
    assert.deepEqual(semanticCut([screen('a',null,22),screen('child','a',22)],opened,manual,h),opened);
    assert.deepEqual(semanticCut([screen('a',null,10),screen('child','a',100)],opened,manual,h),empty);
    assert.deepEqual(semanticCut([screen('a',null,7,84)],empty,manual,h),new Set(['a']));
    assert.deepEqual(semanticCut([screen('a',null,40,0,false),screen('child','a',40,0,false)],opened,manual,h),opened);
    assert.deepEqual(semanticCut([screen('a',null,100),screen('child','a',100)],opened,new Map([['a',false]]),h),empty);
    assert.deepEqual(semanticCut([screen('a',null,1),screen('child','a',100)],empty,new Map([['a',true]]),h),new Set(['child']));
    assert.equal(coreRadiusPx(20,100,true,false,h),communityCap(h));
    assert.equal(coreRadiusPx(2,100,false,false,h),200);
    assert.ok(sameCut(opened,new Set(['child','a'])));
    assert.ok(!sameCut(opened,new Set(['a'])));
});
test('cartographic labels avoid nodes, other labels and busy edges and retain stable placements', () => {
    const {placeLabels,intersects,crossing,compactName,regionalLabels}=require(path.join(process.env.COMPILED,'labels.js'));
    const c=(key,x,y,priority=20)=>({key,x,y,radius:12,w:86,h:18,priority,region:false});
    const hard=[{x:86,y:86,w:28,h:28},{x:65,y:119,w:75,h:27}];
    const edges=[{x:10,y:68,X:290,Y:68},{x:10,y:72,X:290,Y:72}];
    const candidates=[c('a',100,100,100),c('b',180,100),c('c',245,120)];
    const first=placeLabels(candidates,hard,edges,320,240,new Map());
    assert.ok(first.has('a'));
    assert.ok(first.size>=2);
    for(const [key,p] of first) {
        assert.ok(hard.every(r=>!intersects(p,r)));
        assert.ok(p.x>=4&&p.y>=4&&p.x+p.w<=316&&p.y+p.h<=236);
        for(const [other,q] of first) if(key!==other) assert.ok(!intersects(p,q));
    }
    assert.deepEqual(placeLabels([...candidates].reverse(),hard,edges,320,240,first),first);
    assert.ok(!placeLabels([c('hidden',100,100)], [{x:0,y:0,w:320,h:240}],[],320,240,new Map()).size);
    assert.equal(crossing({x:0,y:5,X:20,Y:5},{x:5,y:0,w:10,h:10}),10);
    assert.equal(crossing({x:0,y:20,X:20,Y:20},{x:5,y:0,w:10,h:10}),0);
    assert.equal(compactName('workspace · Mixed modules'),'Mixed modules');
    assert.equal(compactName('obsidian · src'),'obsidian · src');
    const groups=[{key:'parent',side:'after',level:1,members:['a','b','c','d']},{key:'child',side:'after',level:0,members:['a','b','c','d']}];
    assert.deepEqual(regionalLabels(groups,['a','b','c','d'].map(id=>({id,side:'after'}))),new Set(['child']));
});
test('annotation density and explicit priority never force a collision',()=>{
    const {placeLabels,intersects}=require(path.join(process.env.COMPILED,'labels.js'));
    const candidates=Array.from({length:80},(_,i)=>({key:String(i),x:20+i%10*30,y:20+Math.floor(i/10)*25,radius:5,w:55,h:16,priority:i===79?100:20,region:false}));
    const p=placeLabels(candidates,[],[],320,240,new Map());
    assert.ok(p.size>0&&p.size<80);
    assert.ok(p.has('79'));
    const boxes=[...p.values()];
    assert.ok(boxes.every((a,i)=>boxes.slice(i+1).every(b=>!intersects(a,b))));
    assert.ok(boxes.reduce((n,r)=>n+r.w*r.h,0)<=320*240*.10+55*16);
});
test('source totals distinguish missing, partial and zero', () => {
    assert.deepEqual(M.sourceLines([{lines: null}]), {lines: null, unavailable: 1});
    assert.deepEqual(M.sourceLines([{lines: 0}]), {lines: 0, unavailable: 0});
    assert.deepEqual(M.sourceLines([{lines: 4}, {lines: null}]), {lines: 4, unavailable: 1});
});
test('reentrant camera invalidation owns exactly one pending frame', () => {
    const { FrameLoop } = require(path.join(process.env.COMPILED, 'frame.js'));
    const pending = new Map(); let id = 0, frames = 0;
    const schedule = cb => { pending.set(++id, cb); return id; };
    const cancel = i => pending.delete(i);
    const loop = new FrameLoop(() => { frames++; if (frames === 1) { loop.request(); loop.request(); return true; } return false; }, schedule, cancel);
    const tick = () => { const callbacks = [...pending]; pending.clear(); for (const [, callback] of callbacks) callback(0); };
    loop.request(); loop.request(); assert.equal(pending.size, 1);
    tick(); assert.equal(pending.size, 1);
    tick(); assert.equal(frames, 2); assert.equal(pending.size, 0); assert.equal(loop.pending, false);
    loop.request(); loop.cancel(); assert.equal(pending.size, 0);
});
test('independently resized rendering batches own their geometry buffers', () => {
    const { Scene } = require(path.join(process.env.COMPILED, 'view.cjs'));
    const THREE = require('three');
    const template = new THREE.BufferGeometry();
    template.setAttribute('position', new THREE.Float32BufferAttribute([-1,-1,0,1,-1,0,1,1,0,-1,1,0],3));
    template.setIndex([0,1,2,0,2,3]);
    const meshes = new Set(), materials = [];
    const host = {
        world: { add(m) { meshes.add(m); }, remove(m) { meshes.delete(m); } },
        material() { const m = new THREE.ShaderMaterial(); materials.push(m); return m; }
    };
    const allocate = (old, count, order) => Scene.prototype.ensureBatch.call(host, old, template, '', '', count, { iPos: 3 }, order);
    const nodes = allocate(null, 4, 4);
    const nebulae = allocate(null, 2, 1);
    const check = batches => {
        for (const attr of [g => g.index, g => g.getAttribute('position')]) {
            const buffers = [template, ...batches.map(b => b.geometry)].map(attr);
            assert.equal(new Set(buffers).size, buffers.length);
            assert.equal(new Set(buffers.map(b => b.array.buffer)).size, buffers.length);
            for (const b of buffers) assert.deepEqual(b.array, buffers[0].array);
        }
    };
    check([nodes, nebulae]);
    let disposed = false;
    nebulae.geometry.addEventListener('dispose', () => { disposed = true; });
    assert.equal(allocate(nebulae, 1, 1), nebulae);
    const grown = allocate(nebulae, 8, 1);
    assert.ok(disposed);
    assert.ok(!meshes.has(nebulae.mesh) && meshes.has(nodes.mesh) && meshes.has(grown.mesh));
    assert.equal(grown.geometry.instanceCount, 8);
    assert.equal(grown.mesh.material, nebulae.mesh.material);
    check([nodes, nebulae, grown]);
    for (const b of [nodes, grown]) b.geometry.dispose();
    for (const m of materials) m.dispose();
    template.dispose();
});
test('Obsidian lifecycle open is inherited, not object selection', async () => {
    const { ObservatoryView } = require(path.join(process.env.COMPILED, 'view.cjs'));
    const view = new ObservatoryView({});
    let opened = false;
    view.onOpen = async () => { opened = true; };
    await view.open();
    assert.equal(opened, true);
    assert.equal(Object.hasOwn(ObservatoryView.prototype, 'open'), false);
    assert.equal(typeof view.selectTarget, 'function');
});
test('sidebar file selection opens its actual ancestor path', async () => {
    const { ObservatoryView } = require(path.join(process.env.COMPILED, 'view.cjs'));
    const { s, o } = await open('current');
    const view = new ObservatoryView({});
    view.obs = { after: o }; view.state = state(o.facts);
    const group = o.facts.levels[o.facts.level].find(g => g.members.length > 1);
    const target = group.members[0];
    view.save = () => {}; view.dashboard = { open() {} }; view.applyHighlight = () => {};
    view.card = {}; view.chrome = () => {};
    // Exercise the real view render path. Stub only the WebGL/camera and DOM
    // boundaries; replacing render with buildCut(raw state) bypasses the
    // transient selection disclosure that production derives from the target.
    let atlas;
    view.scene = {
        setAtlas(value) { atlas = value; },
        resize() {},
        navigation: { state() { return { spatial: false, target: [0,0,0], distance: 900, direction: [0,0,1] }; } },
        neighbourhoodBounds() { return null; }
    };
    view.render();
    const original = atlas;
    assert.ok(!atlas.nodes.some(n => n.kind === 'file' && n.id === target));
    view.selectTarget({ kind: 'file', side: 'after', id: target });
    const leaves = new Set(atlas.nodes.filter(n => n.kind === 'file').map(n => n.id));
    const expected = new Set([target, ...(o.incoming.get(target) ?? []).map(p => p.source), ...(o.outgoing.get(target) ?? []).map(p => p.target)]);
    for (const id of expected) assert.ok(leaves.has(id), 'Selected file and its direct neighbours must be visible');
    assert.equal(view.state.manual.size, 0);
    conserved(atlas, o.facts.pairs.length);
    view.selectTarget({ kind: 'community', side: 'after', id: group.id, level: o.facts.level });
    assert.deepEqual(atlas, original, 'Leaving file selection restores the original cut');
    s.close();
});


test('language-neutral observation loads without modules or Rust context fields', async () => {
    const {s,o}=await open('neutral-vault');
    assert.equal(o.facts.contexts.length,2);
    assert.deepEqual(new Set(o.facts.contexts.map(c=>c.producer)),new Set(['display','data']));
    assert.equal(o.facts.pairs.length,2);
    const cut=buildCut(o.facts,state(o.facts)); conserved(cut,o.facts.pairs.length);
    const p=o.facts.pairs.find(p=>p.kinds.includes('renders_record'));
    const rows=await o.page(`pair:${p.source}:${p.target}`,0,'relationships');
    assert.equal(rows[0].site.derivation,'template');
    assert.equal(o.files.get(p.source).language,'view');
    s.close();
});


test('integration display cut preserves pair identity and counts', async () => {
    const { s, o } = await open('current'), f = structuredClone(o.facts);
    const p=f.pairs[0], mechanism=p.kinds[0];
    p.boundaries=[mechanism];
    f.boundary_resolution={ [mechanism]: {version:1,producers:Object.keys(f.producers).sort(),
        coverage:{considered:1,contract:1,indirect:0,unresolved:0}} };
    validateOverview(f,o.descriptor);
    const st=state(f); st.allFiles=true; st.integrationOnly=true;
    const a=buildCut(f,st);
    conserved(a,f.pairs.length);
    assert.equal(a.edges.length,1);
    assert.equal(a.edges[0].boundary,true);
    assert.equal(a.edges[0].evidence,p.count);
    assert.equal(a.edges[0].pairs[0].pair,p);
    p.boundaries=['unsupported'];
    assert.throws(()=>validateOverview(f,o.descriptor),/boundary evidence/);
    s.close();
});

test('selection disclosure reveals direct neighbours without changing manual expansion or pair conservation', async () => {
    const { s, o } = await open('large-vault'), f = o.facts, st = state(f);
    const selected = f.files.find(x => (o.incoming.get(x.id)?.length ?? 0) + (o.outgoing.get(x.id)?.length ?? 0) > 2);
    assert.ok(selected);
    const ids = new Set([selected.id, ...(o.incoming.get(selected.id) ?? []).map(p => p.source), ...(o.outgoing.get(selected.id) ?? []).map(p => p.target)]);
    const original = buildCut(f, st);
    const cut = buildCut(f, { ...st, disclose: ids });
    const leaves = new Set(cut.nodes.filter(n => n.kind === 'file').map(n => n.id));
    for (const id of ids) assert.ok(leaves.has(id));
    assert.equal(st.manual.size, 0);
    assert.deepEqual(buildCut(f, st), original);
    conserved(cut, f.pairs.length);
    s.close();
});
test('centred framing fits a sphere in narrow and wide viewports in both projections', () => {
    const { focusDistance } = require(path.join(process.env.COMPILED, 'framing.js'));
    const half = Math.tan(20 * Math.PI / 180), r = 100;
    for (const [w,h] of [[1200,700],[280,700],[700,280],[1,1]]) {
        const d2 = focusDistance(r,w,h,half,false), d3 = focusDistance(r,w,h,half,true);
        const slope = half * Math.min(w,h) / h;
        assert.ok(r / d2 < slope);
        assert.ok(r / Math.sqrt(d3*d3-r*r) < slope);
        assert.ok(d3 > r && Number.isFinite(d3));
    }
});
