/** The single spatial layout model. The same force configuration produces the
 * deterministic initial settle (in the worker) and responds to interactive
 * dragging (main thread), then sleeps. Coordinates are presentation only. */
import { forceSimulation, forceManyBody, forceCollide, forceLink, forceX, forceY, forceZ } from 'd3-force-3d';
export type Vec = [number, number, number];
export type Positions = Record<string, Vec>;
export type LayoutInput = {
    files: { id: string; halo: boolean; role: string }[];
    levels: { id: string; members: string[] }[][];
    pairs: { source: string; target: string; count: number }[];
    anchors: Positions;
};
type Body = {
    index?: number; id: string; x: number; y: number; z: number; vx?: number; vy?: number; vz?: number;
    fx?: number | null; fy?: number | null; fz?: number | null; leaf: number; top: number;
};
type Link = { source: number | Body; target: number | Body; count: number; relation: 0 | 1 | 2 };
type CustomForce = ((alpha: number) => void) & { initialize?: (nodes: Body[]) => void };
/** World units. One node spacing is roughly six units. */
export const LAYOUT = { collide: 3.2, intraLeaf: 9, intraTop: 16, cross: 34, gap: 14, belt: 30, slot: 6 } as const;
const golden = Math.PI * (3 - Math.sqrt(5));
export function lcg(seed = 0x92c819) { return () => { seed = (Math.imul(1664525, seed) + 1013904223) >>> 0; return seed / 4294967296; }; }

/** Partition-derived structure: deepest (leaf) and coarsest (top) community per body. */
type Model = { bodies: Body[]; links: Link[]; leaves: number; tops: number; topSize: number[] };
function model(input: LayoutInput, positions: (id: string, i: number) => Vec): Model {
    const body = input.files.filter(f => !f.halo).map(f => f.id).sort();
    const index = new Map(body.map((id, i) => [id, i]));
    const member = (level: { id: string; members: string[] }[] | undefined) => { const m = new Map<string, number>(); level?.forEach((g, n) => g.members.forEach(i => m.set(i, n))); return m; };
    const leafOf = member(input.levels[0]), topOf = member(input.levels.at(-1));
    const leaves = input.levels[0]?.length ?? 0, tops = input.levels.at(-1)?.length ?? 0;
    const bodies: Body[] = body.map((id, i) => { const p = positions(id, i); return { id, x: p[0], y: p[1], z: p[2], leaf: leafOf.get(id) ?? -1 - i, top: topOf.get(id) ?? -1 - i }; });
    const topSize = new Array(tops).fill(0);
    for (const b of bodies) if (b.top >= 0) topSize[b.top]++;
    const merged = new Map<string, Link>();
    for (const p of input.pairs) {
        const a = index.get(p.source), b = index.get(p.target);
        if (a === undefined || b === undefined || a === b) continue;
        const [s, t] = a < b ? [a, b] : [b, a], key = s + ':' + t;
        const old = merged.get(key);
        if (old) { old.count += p.count; continue; }
        const relation = bodies[s].leaf === bodies[t].leaf ? 0 : bodies[s].top === bodies[t].top ? 1 : 2;
        merged.set(key, { source: s, target: t, count: p.count, relation });
    }
    return { bodies, links: [...merged.values()], leaves, tops, topSize };
}

/** Pulls each file toward the live centroid of its leaf and top communities. */
function cohesion(m: Model, leafK: number, topK: number): CustomForce {
    const lc = new Float64Array(m.leaves * 4), tc = new Float64Array(m.tops * 4);
    return alpha => {
        lc.fill(0); tc.fill(0);
        for (const b of m.bodies) {
            if (b.leaf >= 0) { const o = b.leaf * 4; lc[o] += b.x; lc[o + 1] += b.y; lc[o + 2] += b.z; lc[o + 3]++; }
            if (b.top >= 0) { const o = b.top * 4; tc[o] += b.x; tc[o + 1] += b.y; tc[o + 2] += b.z; tc[o + 3]++; }
        }
        for (const b of m.bodies) {
            for (const [arr, id, k] of [[lc, b.leaf, leafK], [tc, b.top, topK]] as const) {
                if (id < 0) continue;
                const o = id * 4, n = arr[o + 3];
                if (n < 2) continue;
                b.vx! += (arr[o] / n - b.x) * k * alpha; b.vy! += (arr[o + 1] / n - b.y) * k * alpha; b.vz! += (arr[o + 2] / n - b.z) * k * alpha;
            }
        }
    };
}
/** Top-level communities behave as soft discs that keep a visible gap. Sweep-and-prune
 * over centroids sorted by x avoids unrestricted quadratic pair checks. */
function separation(m: Model, strength: number): CustomForce {
    const n = m.tops, c = new Float64Array(n * 3), radius = m.topSize.map(s => 6 * Math.sqrt(s) + 6), shift = new Float64Array(n * 3);
    const order = [...Array(n).keys()].filter(i => m.topSize[i] > 1), maxR = Math.max(0, ...order.map(i => radius[i]));
    return alpha => {
        if (order.length < 2) return;
        c.fill(0); shift.fill(0);
        for (const b of m.bodies) if (b.top >= 0) { c[b.top * 3] += b.x; c[b.top * 3 + 1] += b.y; c[b.top * 3 + 2] += b.z; }
        for (const i of order) for (let k = 0; k < 3; k++) c[i * 3 + k] /= m.topSize[i];
        order.sort((a, b) => c[a * 3] - c[b * 3]);
        for (let x = 0; x < order.length; x++) {
            const i = order[x];
            for (let y = x + 1; y < order.length; y++) {
                const j = order[y], dx = c[j * 3] - c[i * 3];
                if (dx > radius[i] + maxR + LAYOUT.gap) break;
                const dy = c[j * 3 + 1] - c[i * 3 + 1], dz = c[j * 3 + 2] - c[i * 3 + 2];
                const d = Math.hypot(dx, dy, dz) || 1e-3, want = radius[i] + radius[j] + LAYOUT.gap;
                if (d >= want) continue;
                const push = (want - d) / d * strength * alpha, wi = m.topSize[j] / (m.topSize[i] + m.topSize[j]), wj = 1 - wi;
                shift[i * 3] -= dx * push * wi; shift[i * 3 + 1] -= dy * push * wi; shift[i * 3 + 2] -= dz * push * wi;
                shift[j * 3] += dx * push * wj; shift[j * 3 + 1] += dy * push * wj; shift[j * 3 + 2] += dz * push * wj;
            }
        }
        for (const b of m.bodies) if (b.top >= 0 && m.topSize[b.top] > 1) { b.vx! += shift[b.top * 3]; b.vy! += shift[b.top * 3 + 1]; b.vz! += shift[b.top * 3 + 2]; }
    };
}
/** The single force configuration shared by settle and interaction. */
function simulation(m: Model, interactive: boolean) {
    const sim = forceSimulation<Body>(m.bodies, 3).stop().randomSource(lcg()).velocityDecay(.42).alphaDecay(interactive ? .04 : 1 - Math.pow(.001, 1 / 320));
    const degree = new Uint32Array(m.bodies.length);
    for (const l of m.links) { degree[l.source as number]++; degree[l.target as number]++; }
    const distance = [LAYOUT.intraLeaf, LAYOUT.intraTop, LAYOUT.cross], factor = [1, .6, .14];
    sim.force('link', forceLink<Body, Link>(m.links).distance(l => distance[l.relation]).strength(l => {
        const s = typeof l.source === 'object' ? l.source.index! : l.source, t = typeof l.target === 'object' ? l.target.index! : l.target;
        return Math.min(1, factor[l.relation] * (1 + Math.log2(l.count) * .12) / Math.min(degree[s], degree[t]));
    }));
    sim.force('charge', forceManyBody<Body>().strength(-28).theta(.9).distanceMax(260));
    sim.force('cohesion', cohesion(m, .085, .035));
    sim.force('separation', separation(m, .5));
    sim.force('collide', forceCollide<Body>(LAYOUT.collide).strength(.85).iterations(1));
    sim.force('x', forceX<Body>(0).strength(.012)).force('y', forceY<Body>(0).strength(.012)).force('z', forceZ<Body>(0).strength(.09));
    return sim;
}

/** Hierarchical seed: top-level communities are first arranged as a small quotient
 * simulation weighted by cross-community pairs; members spiral around their leaf. */
function seed(input: LayoutInput): (id: string, i: number) => Vec {
    const top = input.levels.at(-1) ?? [], leaf = input.levels[0] ?? [];
    const halo = new Set(input.files.filter(f => f.halo).map(f => f.id));
    const groups = top.map((g, n) => ({ n, members: g.members.filter(i => !halo.has(i)).sort() })).filter(g => g.members.length);
    groups.sort((a, b) => b.members.length - a.members.length || a.n - b.n);
    const owner = new Map<string, number>();
    groups.forEach((g, k) => g.members.forEach(i => owner.set(i, k)));
    type Q = { index?: number; x: number; y: number; z: number; vx?: number; vy?: number; vz?: number; r: number };
    const q: Q[] = groups.map((g, k) => { const r = 6 * Math.sqrt(g.members.length) + 6, d = 18 * Math.sqrt(k + .5); return { x: d * Math.cos(k * golden), y: d * Math.sin(k * golden), z: 0, r }; });
    const weights = new Map<string, { source: number; target: number; w: number }>();
    for (const p of input.pairs) {
        const a = owner.get(p.source), b = owner.get(p.target);
        if (a === undefined || b === undefined || a === b) continue;
        const k = a < b ? a + ':' + b : b + ':' + a, e = weights.get(k);
        if (e) e.w++; else weights.set(k, { source: Math.min(a, b), target: Math.max(a, b), w: 1 });
    }
    if (q.length > 1) {
        const s = forceSimulation<Q>(q, 3).stop().randomSource(lcg(7)).velocityDecay(.4);
        s.force('charge', forceManyBody<Q>().strength(n => -n.r * n.r * .8));
        s.force('link', forceLink<Q, { source: number | Q; target: number | Q; w: number }>([...weights.values()]).distance(l => (l.source as Q).r + (l.target as Q).r + LAYOUT.gap).strength(l => Math.min(.6, .08 + Math.log2(l.w + 1) * .06)));
        s.force('collide', forceCollide<Q>(n => n.r + LAYOUT.gap / 2).strength(1).iterations(2));
        s.force('x', forceX<Q>(0).strength(.03)).force('y', forceY<Q>(0).strength(.03)).force('z', forceZ<Q>(0).strength(.4));
        s.tick(240);
    }
    const leafOf = new Map<string, number>();
    leaf.forEach((g, n) => g.members.forEach(i => leafOf.set(i, n)));
    const at = new Map<string, Vec>();
    groups.forEach((g, k) => {
        const byLeaf = new Map<number, string[]>();
        for (const i of g.members) { const l = leafOf.get(i) ?? -1; const v = byLeaf.get(l) ?? []; v.push(i); byLeaf.set(l, v); }
        const subs = [...byLeaf.values()].sort((a, b) => b.length - a.length || a[0].localeCompare(b[0]));
        subs.forEach((ids, s) => {
            const d = subs.length > 1 ? 7 * Math.sqrt(s + .5) * Math.sqrt(subs[0].length) * .5 : 0, cx = q[k].x + d * Math.cos(s * golden), cy = q[k].y + d * Math.sin(s * golden);
            ids.forEach((i, m) => { const r = 3.4 * Math.sqrt(m + .5), t = m * golden; at.set(i, [cx + r * Math.cos(t), cy + r * Math.sin(t), q[k].z + Math.sin(t * 3) * 1.5]); });
        });
    });
    return (id, i) => at.get(id) ?? [40 * Math.cos(i * golden), 40 * Math.sin(i * golden), 0];
}

/** Files without any observed pair occupy an ordered belt outside the body,
 * grouped by role. They never pull on the architecture. */
function belt(files: LayoutInput['files'], radius: number, out: Positions) {
    const halo = files.filter(f => f.halo && !out[f.id]).sort((a, b) => a.role.localeCompare(b.role) || a.id.localeCompare(b.id));
    let r = radius, done = 0, ring = 0;
    while (done < halo.length) {
        const cap = Math.max(12, Math.floor(2 * Math.PI * r / LAYOUT.slot)), n = Math.min(cap, halo.length - done);
        for (let k = 0; k < n; k++) { const t = (k + (ring % 2) * .5) / n * Math.PI * 2 + Math.PI / 2; out[halo[done + k].id] = [r * Math.cos(t), r * Math.sin(t), 0]; }
        done += n; ring++; r += LAYOUT.slot * 1.4;
    }
}
function extent(ps: Vec[]) { let r = 0; for (const p of ps) r = Math.max(r, Math.hypot(p[0], p[1])); return r; }

/** Deterministic initial layout. Anchored files keep their exact coordinates;
 * only unanchored files move (historical candidate correspondence). */
export function compute(input: LayoutInput): Positions {
    const anchors = input.anchors, anchored = input.files.some(f => anchors[f.id]);
    const start = seed(input);
    const m = model(input, (id, i) => anchors[id] ?? start(id, i));
    if (anchored) {
        const tops = new Map<number, Vec[]>();
        for (const b of m.bodies) if (anchors[b.id]) { const v = tops.get(b.top) ?? []; v.push(anchors[b.id]); tops.set(b.top, v); }
        m.bodies.forEach((b, i) => {
            const a = anchors[b.id];
            if (a) { b.fx = a[0]; b.fy = a[1]; b.fz = a[2]; return; }
            const near = tops.get(b.top);
            if (near?.length) { const c = near.reduce((s, p) => [s[0] + p[0], s[1] + p[1], s[2] + p[2]] as Vec, [0, 0, 0] as Vec).map(x => x / near.length); b.x = c[0] + 8 * Math.cos(i * golden); b.y = c[1] + 8 * Math.sin(i * golden); b.z = c[2]; }
        });
    }
    if (m.bodies.length > 1) simulation(m, false).tick(anchored ? 200 : 320);
    const out: Positions = {};
    for (const b of m.bodies) out[b.id] = anchors[b.id] ?? [b.x, b.y, b.z];
    if (!anchored && m.bodies.length) {
        // Recentre the free layout so the camera's origin is the architecture's centroid.
        const c = [0, 1, 2].map(k => m.bodies.reduce((s, b) => s + out[b.id][k], 0) / m.bodies.length);
        for (const b of m.bodies) out[b.id] = out[b.id].map((v, k) => v - c[k]) as Vec;
    }
    for (const f of input.files) if (f.halo && anchors[f.id]) out[f.id] = anchors[f.id];
    belt(input.files, extent(Object.values(out)) + LAYOUT.belt, out);
    return out;
}

/** Main-thread instance of the same model. It starts asleep at the settled
 * coordinates; dragging wakes it, and it returns to sleep on its own. */
export class Physics {
    readonly ids: string[];
    readonly index: Map<string, number>;
    readonly xyz: Float32Array;
    private bodyOf: Int32Array;
    private m: Model;
    private sim: ReturnType<typeof simulation> | null;
    private held = new Set<number>();
    constructor(input: LayoutInput, positions: Positions) {
        this.ids = input.files.map(f => f.id);
        this.index = new Map(this.ids.map((id, i) => [id, i]));
        this.xyz = new Float32Array(this.ids.length * 3);
        this.ids.forEach((id, i) => { const p = positions[id]; this.xyz.set(p, i * 3); });
        this.m = model(input, id => positions[id]);
        this.bodyOf = new Int32Array(this.ids.length).fill(-1);
        this.m.bodies.forEach((b, n) => this.bodyOf[this.index.get(b.id)!] = n);
        this.sim = this.m.bodies.length > 1 ? simulation(this.m, true).alpha(0) : null;
    }
    get awake() { return !!this.sim && (this.sim.alpha() >= this.sim.alphaMin() || this.held.size > 0); }
    /** Runs ticks within a frame budget. Returns true when coordinates changed. */
    step(budget = 6): boolean {
        const sim = this.sim;
        if (!sim || !this.awake) return false;
        const start = performance.now();
        do sim.tick(1); while (sim.alpha() >= sim.alphaMin() && performance.now() - start < budget);
        for (const b of this.m.bodies) { const i = this.index.get(b.id)! * 3; this.xyz[i] = b.x; this.xyz[i + 1] = b.y; this.xyz[i + 2] = b.z; }
        return true;
    }
    /** Holds files at explicit coordinates (rigid group drag) and reheats gently. */
    hold(files: number[], at: (file: number) => Vec) {
        for (const f of files) {
            const p = at(f), n = this.bodyOf[f];
            this.xyz.set(p, f * 3);
            if (n < 0) continue;
            const b = this.m.bodies[n];
            b.fx = p[0]; b.fy = p[1]; b.fz = p[2]; b.x = p[0]; b.y = p[1]; b.z = p[2];
            this.held.add(n);
        }
        if (this.sim && this.held.size) this.sim.alphaTarget(.12).alpha(Math.max(this.sim.alpha(), .12));
    }
    release() {
        for (const n of this.held) { const b = this.m.bodies[n]; b.fx = b.fy = b.fz = null; }
        this.held.clear();
        this.sim?.alphaTarget(0);
    }
    position(file: number): Vec { return [this.xyz[file * 3], this.xyz[file * 3 + 1], this.xyz[file * 3 + 2]]; }
}
