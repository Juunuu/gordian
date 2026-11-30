import * as THREE from 'three';
import { Navigation } from './navigation';
import type { Atlas, Group, Representative, VisibleEdge, Vec } from './atlas';
import type { Side } from './artifacts';
import * as glsl from './shaders';
export type Pick = { kind: 'node'; value: Representative } | { kind: 'edge'; value: VisibleEdge };
export type Settings = { light: boolean; glow: boolean; reduced: boolean; quality: number; stars: boolean };
/** Live file coordinates for one observation, owned by the layout model. */
export type Source = { index: Map<string, number>; xyz: Float32Array };
export type Highlight = { nodes: Set<string>; edge: string | null };
export interface Hooks {
    frame(now: number): boolean;
    click(p: Pick | null, e: PointerEvent): void;
    dblclick(p: Pick | null): void;
    hover(p: Pick | null, x: number, y: number): void;
    drag(phase: 'start' | 'move' | 'end', node: Representative, delta: Vec): void;
    camera(): void;
    failure(message: string): void;
}
const MIN_PX = 3.6, GLOW_EXTENT = 3.4, TRANSITION = 520;
const OUT = new THREE.Color('#ffc46b'), IN = new THREE.Color('#62d6ff'), INTERNAL = new THREE.Color('#f2f5ff');
const OUT_L = new THREE.Color('#b86e00'), IN_L = new THREE.Color('#0077a8'), INTERNAL_L = new THREE.Color('#27344d');
const STATUS: Record<string, string> = { 'observed-addition': '#69dfb0', 'observed-removal': '#e6aa72', 'no-longer-observed': '#b4bac9', 'composition-changed': '#c8a3ed', retained: '#5d7190' };
const MARK: Record<string, number> = { added: 1, removed: 2, modified: 3, 'relocation-candidate': 3, ambiguous: 3, 'unknown-content': 3 };
const ease = (p: number) => 1 - Math.pow(1 - p, 3);
const col = new THREE.Color(), col2 = new THREE.Color();
type Batch = { mesh: THREE.Mesh; geometry: THREE.InstancedBufferGeometry; attrs: Record<string, THREE.InstancedBufferAttribute> };
function batch(base: THREE.BufferGeometry, material: THREE.ShaderMaterial, count: number, layout: Record<string, number>, order: number): Batch {
    const geometry = new THREE.InstancedBufferGeometry();
    geometry.index = base.index; geometry.setAttribute('position', base.getAttribute('position'));
    const attrs: Batch['attrs'] = {};
    for (const [name, size] of Object.entries(layout)) { const a = new THREE.InstancedBufferAttribute(new Float32Array(Math.max(1, count) * size), size); a.setUsage(THREE.DynamicDrawUsage); geometry.setAttribute(name, a); attrs[name] = a; }
    geometry.instanceCount = count;
    const mesh = new THREE.Mesh(geometry, material);
    mesh.frustumCulled = false; mesh.renderOrder = order;
    return { mesh, geometry, attrs };
}
function quad() { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3)); g.setIndex([0, 1, 2, 0, 2, 3]); return g; }
function ribbon(segments = 18) { const p: number[] = [], idx: number[] = []; for (let i = 0; i <= segments; i++) { p.push(i / segments, -1, 0, i / segments, 1, 0); if (i < segments) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } } const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(idx); return g; }
function arrowShape() { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([1, 0, 0, -.9, .62, 0, -.9, -.62, 0], 3)); g.setIndex([0, 1, 2]); return g; }

/** The single WebGL renderer. Renders on demand; loops only while the camera,
 * a transition or the layout is moving. Labels are a bounded DOM overlay. */
export class Scene {
    readonly renderer: THREE.WebGLRenderer;
    readonly navigation: Navigation;
    readonly canvas: HTMLCanvasElement;
    private world = new THREE.Scene();
    private sky = new THREE.Scene();
    private skyCamera = new THREE.PerspectiveCamera(40, 1, .1, 4000);
    private backdrop: THREE.Mesh;
    private stars: THREE.Points;
    private labelLayer: HTMLDivElement;
    private labels: HTMLDivElement[] = [];
    private resizeObserver: ResizeObserver;
    private atlas: Atlas | null = null;
    private sources: Partial<Record<Side, Source>> = {};
    private nodeIndex = new Map<string, number>();
    private memberOffsets = new Int32Array(1);
    private memberIndex = new Int32Array(0);
    private groupOffsets = new Int32Array(1);
    private groupIndex = new Int32Array(0);
    private pos = new Float32Array(0);      // displayed node coordinates
    private target = new Float32Array(0);   // layout node coordinates
    private from = new Float32Array(0);     // transition origin
    private fade = new Float32Array(0);     // 0 → 1 for newly visible nodes
    private extent = new Float32Array(0);   // spatial radius of a community's members
    private groupPos = new Float32Array(0);
    private screen = new Float32Array(0);   // x, y, radius px, on-screen
    private transitionStart = 0;
    private nodes: Batch | null = null;
    private nebulae: Batch | null = null;
    private edges: Batch | null = null;
    private arrows: Batch | null = null;
    private dust: THREE.Points | null = null;
    private dustOwner = new Int32Array(0);
    private materials: THREE.ShaderMaterial[] = [];
    private geometries = { quad: quad(), ribbon: ribbon(), arrow: arrowShape() };
    private highlight: Highlight = { nodes: new Set(), edge: null };
    private hovered: string | null = null;
    private frame = 0;
    private closed = false;
    private lost = false;
    private dirty = true;
    private width = 1;
    private height = 1;
    private pointer: { x: number; y: number; id: number; node: Representative | null; dragging: boolean; origin: THREE.Vector3; plane: THREE.Plane } | null = null;
    private hoverAt: [number, number] | null = null;
    private hoverTimer = 0;
    private skyMaterial: THREE.ShaderMaterial;
    private backdropMaterial: THREE.ShaderMaterial;
    constructor(private host: HTMLElement, private settings: Settings, private hooks: Hooks) {
        this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'default', premultipliedAlpha: true });
        this.renderer.outputColorSpace = THREE.SRGBColorSpace;
        this.renderer.autoClear = false;
        this.canvas = this.renderer.domElement;
        this.canvas.tabIndex = 0;
        this.canvas.className = 'gd-canvas';
        this.canvas.setAttribute('aria-label', 'Architecture map. Use the sidebar or search for keyboard navigation.');
        host.appendChild(this.canvas);
        this.labelLayer = host.ownerDocument.createElement('div');
        this.labelLayer.className = 'gd-labels';
        this.labelLayer.setAttribute('aria-hidden', 'true');
        host.appendChild(this.labelLayer);
        // Registered before the controls so a press on a node can claim the gesture.
        this.canvas.addEventListener('pointerdown', this.pointerDown);
        this.navigation = new Navigation(this.canvas, this.cameraChanged, () => this.settings.reduced);
        this.canvas.addEventListener('pointermove', this.pointerMove);
        this.canvas.addEventListener('pointerup', this.pointerUp);
        this.canvas.addEventListener('pointercancel', this.pointerUp);
        this.canvas.addEventListener('pointerleave', this.pointerLeave);
        this.canvas.addEventListener('dblclick', this.doubleClick);
        this.canvas.addEventListener('keydown', this.key);
        this.canvas.addEventListener('webglcontextlost', this.contextLost);
        this.canvas.addEventListener('webglcontextrestored', this.contextRestored);
        this.backdropMaterial = new THREE.ShaderMaterial({ vertexShader: glsl.backdropVertex, fragmentShader: glsl.backdropFragment, depthTest: false, depthWrite: false, uniforms: { uTop: { value: new THREE.Color() }, uBottom: { value: new THREE.Color() }, uHazeA: { value: new THREE.Color() }, uHazeB: { value: new THREE.Color() }, uAspect: { value: 1 } } });
        this.backdrop = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.backdropMaterial);
        this.backdrop.frustumCulled = false;
        this.skyMaterial = new THREE.ShaderMaterial({ vertexShader: glsl.skyVertex, fragmentShader: glsl.skyFragment, transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uRatio: { value: 1 } } });
        this.stars = this.makeStars();
        this.sky.add(this.backdrop, this.stars);
        this.resizeObserver = new ResizeObserver(() => this.resize());
        this.resizeObserver.observe(host);
        this.updateSettings(settings);
    }
    /** Static procedural sky: tiny, dim, untouchable points at infinity, distinct from files. */
    private makeStars() {
        const n = 2400, p = new Float32Array(n * 3), size = new Float32Array(n), bright = new Float32Array(n), tint = new Float32Array(n * 3);
        let seed = 0x5eed;
        const rnd = () => { seed = (Math.imul(1664525, seed) + 1013904223) >>> 0; return seed / 4294967296; };
        for (let i = 0; i < n; i++) {
            const u = rnd() * 2 - 1, t = rnd() * Math.PI * 2, r = Math.sqrt(1 - u * u);
            p.set([r * Math.cos(t) * 1000, r * Math.sin(t) * 1000, u * 1000], i * 3);
            const big = rnd() > .97;
            size[i] = big ? 1.7 + rnd() * .8 : .7 + rnd() * .8;
            bright[i] = big ? .5 + rnd() * .25 : .12 + rnd() * .3;
            col.setHSL(.55 + (rnd() - .5) * .25, .35 * rnd(), .85);
            tint.set([col.r, col.g, col.b], i * 3);
        }
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(p, 3));
        g.setAttribute('aSize', new THREE.BufferAttribute(size, 1));
        g.setAttribute('aBright', new THREE.BufferAttribute(bright, 1));
        g.setAttribute('aTint', new THREE.BufferAttribute(tint, 3));
        const s = new THREE.Points(g, this.skyMaterial);
        s.frustumCulled = false;
        return s;
    }
    updateSettings(settings: Settings) {
        const rebuild = !!this.atlas && !!this.nodes && settings.light !== this.settings.light;
        this.settings = settings;
        const light = settings.light, u = this.backdropMaterial.uniforms;
        (u.uTop.value as THREE.Color).set(light ? '#f7f9fc' : '#0b1430');
        (u.uBottom.value as THREE.Color).set(light ? '#e4e9f1' : '#02040b');
        (u.uHazeA.value as THREE.Color).set(light ? '#000000' : '#21164f').multiplyScalar(light ? 0 : .55);
        (u.uHazeB.value as THREE.Color).set(light ? '#000000' : '#073443').multiplyScalar(light ? 0 : .5);
        this.stars.visible = settings.stars && !light;
        for (const m of this.materials) if (m.uniforms.uLight) m.uniforms.uLight.value = light ? 1 : 0;
        for (const m of this.materials) if (m.uniforms.uGlow) m.uniforms.uGlow.value = settings.glow ? .42 : 0;
        this.resize();
        // Blend modes differ per theme (additive light on midnight, normal ink on porcelain).
        if (rebuild) { this.disposeBatches(); this.build(); this.dirty = true; this.updatePositions(performance.now()); }
        else if (this.atlas) this.restyle();
    }
    private resize() {
        if (this.closed) return;
        this.width = Math.max(1, this.host.clientWidth); this.height = Math.max(1, this.host.clientHeight);
        const ratio = Math.max(.75, Math.min(this.host.ownerDocument.defaultView?.devicePixelRatio ?? 1, this.settings.quality));
        this.renderer.setPixelRatio(ratio);
        this.renderer.setSize(this.width, this.height, false);
        this.navigation.resize(this.width, this.height);
        this.skyCamera.aspect = this.width / this.height; this.skyCamera.updateProjectionMatrix();
        this.backdropMaterial.uniforms.uAspect.value = this.width / this.height;
        this.skyMaterial.uniforms.uRatio.value = ratio;
        for (const m of this.materials) { m.uniforms.uViewport?.value.set(this.width * ratio, this.height * ratio); if (m.uniforms.uRatio) m.uniforms.uRatio.value = ratio; }
        this.invalidate();
    }
    private material(vertexShader: string, fragmentShader: string, additive = false) {
        const ratio = this.renderer.getPixelRatio();
        const m = new THREE.ShaderMaterial({ vertexShader, fragmentShader, side: THREE.DoubleSide, transparent: true, depthTest: false, depthWrite: false, premultipliedAlpha: true, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending, uniforms: { uViewport: { value: new THREE.Vector2(this.width * ratio, this.height * ratio) }, uRatio: { value: ratio }, uMinPx: { value: MIN_PX }, uGlowExtent: { value: GLOW_EXTENT }, uGlow: { value: this.settings.glow ? .42 : 0 }, uLight: { value: this.settings.light ? 1 : 0 } } });
        this.materials.push(m);
        return m;
    }
    invalidate = () => { if (!this.closed && !this.lost && !this.frame) this.frame = requestAnimationFrame(this.loop); };
    private cameraChanged = () => { this.invalidate(); this.hooks.camera(); };
    private loop = (now: number) => {
        this.frame = 0;
        if (this.closed || this.lost) return;
        let active = false;
        if (this.hooks.frame(now)) { this.dirty = true; active = true; }
        if (this.navigation.update(now)) active = true;
        const transitioning = this.atlas !== null && now - this.transitionStart < TRANSITION && !this.settings.reduced;
        if (transitioning) active = true;
        if (this.dirty || transitioning) this.updatePositions(now);
        this.render();
        if (active) this.frame = requestAnimationFrame(this.loop);
    };
    private render() {
        const camera = this.navigation.camera;
        camera.updateMatrixWorld();
        this.skyCamera.quaternion.copy(this.navigation.spatial ? this.navigation.perspective.quaternion : new THREE.Quaternion());
        this.skyCamera.updateMatrixWorld();
        this.renderer.clear();
        this.renderer.render(this.sky, this.skyCamera);
        this.renderer.render(this.world, camera);
        this.project();
        this.drawLabels();
    }

    // ── Atlas and positions ────────────────────────────────────────────────
    setAtlas(atlas: Atlas, sources: Partial<Record<Side, Source>>) {
        const previous = this.atlas, prevPos = this.pos, prevIndex = this.nodeIndex;
        const prevOwner = new Map<string, number>();
        if (previous) previous.nodes.forEach((n, i) => { for (const m of n.members) prevOwner.set(n.side + m, i); });
        this.disposeBatches();
        this.atlas = atlas; this.sources = sources;
        const n = atlas.nodes.length;
        this.nodeIndex = new Map(atlas.nodes.map((x, i) => [x.key, i]));
        const offsets = new Int32Array(n + 1), members: number[] = [];
        atlas.nodes.forEach((x, i) => { const s = sources[x.side]!; for (const m of x.members) members.push(s.index.get(m)!); offsets[i + 1] = members.length; });
        this.memberOffsets = offsets; this.memberIndex = Int32Array.from(members);
        const gOff = new Int32Array(atlas.groups.length + 1), gIdx: number[] = [];
        atlas.groups.forEach((g, i) => { const s = sources[g.side]!; for (const m of g.members) gIdx.push(s.index.get(m)!); gOff[i + 1] = gIdx.length; });
        this.groupOffsets = gOff; this.groupIndex = Int32Array.from(gIdx);
        this.pos = new Float32Array(n * 3); this.target = new Float32Array(n * 3); this.from = new Float32Array(n * 3); this.fade = new Float32Array(n).fill(1);
        this.extent = new Float32Array(n); this.groupPos = new Float32Array(atlas.groups.length * 4); this.screen = new Float32Array(n * 4);
        this.computeTargets();
        // Transition origin: the previous position of the same key, or of the representative that held its first member.
        atlas.nodes.forEach((x, i) => {
            const same = prevIndex.get(x.key);
            const owner = same ?? prevOwner.get(x.side + x.members[0]);
            if (owner !== undefined && previous) { this.from.set(prevPos.subarray(owner * 3, owner * 3 + 3), i * 3); this.fade[i] = same !== undefined ? 1 : .15; }
            else { this.from.set(this.target.subarray(i * 3, i * 3 + 3), i * 3); this.fade[i] = previous ? 0 : 1; }
        });
        this.transitionStart = previous && !this.settings.reduced ? performance.now() : -Infinity;
        this.build();
        this.dirty = true;
        this.updatePositions(performance.now());
        this.invalidate();
    }
    private computeTargets() {
        const atlas = this.atlas!, o = this.memberOffsets, idx = this.memberIndex;
        atlas.nodes.forEach((x, i) => {
            const xyz = this.sources[x.side]!.xyz;
            let cx = 0, cy = 0, cz = 0;
            const a = o[i], b = o[i + 1];
            for (let k = a; k < b; k++) { const j = idx[k] * 3; cx += xyz[j]; cy += xyz[j + 1]; cz += xyz[j + 2]; }
            const c = b - a; cx /= c; cy /= c; cz /= c;
            let r = 0;
            if (c > 1) for (let k = a; k < b; k++) { const j = idx[k] * 3; r = Math.max(r, Math.hypot(xyz[j] - cx, xyz[j + 1] - cy, xyz[j + 2] - cz)); }
            this.target[i * 3] = cx; this.target[i * 3 + 1] = cy; this.target[i * 3 + 2] = cz; this.extent[i] = r;
        });
        const go = this.groupOffsets, gi = this.groupIndex;
        atlas.groups.forEach((g, i) => {
            const xyz = this.sources[g.side]!.xyz;
            let cx = 0, cy = 0, cz = 0;
            for (let k = go[i]; k < go[i + 1]; k++) { const j = gi[k] * 3; cx += xyz[j]; cy += xyz[j + 1]; cz += xyz[j + 2]; }
            const c = go[i + 1] - go[i]; cx /= c; cy /= c; cz /= c;
            let r = 0;
            for (let k = go[i]; k < go[i + 1]; k++) { const j = gi[k] * 3; r = Math.max(r, Math.hypot(xyz[j] - cx, xyz[j + 1] - cy, xyz[j + 2] - cz)); }
            this.groupPos.set([cx, cy, cz, r], i * 4);
        });
    }
    /** Positions changed in the layout model (dragging or settling). */
    positionsChanged() { this.dirty = true; this.invalidate(); }
    private updatePositions(now: number) {
        const atlas = this.atlas;
        if (!atlas || !this.nodes) return;
        this.computeTargets();
        const p = this.settings.reduced ? 1 : Math.min(1, Math.max(0, (now - this.transitionStart) / TRANSITION)), t = ease(p);
        const n = atlas.nodes.length, np = this.nodes.attrs.iPos.array as Float32Array, na = this.nodes.attrs.iAlpha.array as Float32Array;
        for (let i = 0; i < n * 3; i++) this.pos[i] = this.from[i] + (this.target[i] - this.from[i]) * t;
        np.set(this.pos);
        for (let i = 0; i < n; i++) na[i] = (this.fade[i] + (1 - this.fade[i]) * t) * (atlas.nodes[i].ghost ? .7 : atlas.nodes[i].halo ? .5 : 1);
        this.nodes.attrs.iPos.needsUpdate = true; this.nodes.attrs.iAlpha.needsUpdate = true;
        // Nebulae: expanded groups, then a territory around each collapsed community.
        if (this.nebulae) {
            const pa = this.nebulae.attrs.iPos.array as Float32Array, sa = this.nebulae.attrs.iSize.array as Float32Array, aa = this.nebulae.attrs.iAlpha.array as Float32Array;
            let k = 0;
            atlas.groups.forEach((g, i) => { pa.set(this.groupPos.subarray(i * 4, i * 4 + 3), k * 3); sa[k] = this.groupPos[i * 4 + 3] + 9; aa[k] = (this.settings.light ? .16 : .2) * (g.level > 0 && atlas.groups.some(o => o.level > g.level) ? .8 : 1) * t + .05 * (1 - t); k++; });
            atlas.nodes.forEach((x, i) => {
                if (x.kind !== 'community') return;
                pa.set(this.pos.subarray(i * 3, i * 3 + 3), k * 3);
                sa[k] = Math.max(x.size * 2.6, this.extent[i] + 6);
                aa[k] = (this.settings.light ? .3 : .34) * na[i]; k++;
            });
            for (const name of ['iPos', 'iSize', 'iAlpha']) this.nebulae.attrs[name].needsUpdate = true;
        }
        if (this.edges && this.arrows) {
            const ea = this.edges.attrs.iA.array as Float32Array, eb = this.edges.attrs.iB.array as Float32Array;
            atlas.edges.forEach((e, i) => { const a = this.nodeIndex.get(e.from)!, b = this.nodeIndex.get(e.to)!; ea.set(this.pos.subarray(a * 3, a * 3 + 3), i * 3); eb.set(this.pos.subarray(b * 3, b * 3 + 3), i * 3); });
            (this.arrows.attrs.iA.array as Float32Array).set(ea); (this.arrows.attrs.iB.array as Float32Array).set(eb);
            for (const b of [this.edges, this.arrows]) { b.attrs.iA.needsUpdate = true; b.attrs.iB.needsUpdate = true; }
        }
        if (this.dust) {
            const d = this.dust.geometry.getAttribute('position') as THREE.BufferAttribute, arr = d.array as Float32Array, o = this.memberOffsets, idx = this.memberIndex;
            let k = 0;
            atlas.nodes.forEach((x, i) => {
                if (x.kind !== 'community') return;
                const xyz = this.sources[x.side]!.xyz;
                const ox = this.pos[i * 3] - this.target[i * 3], oy = this.pos[i * 3 + 1] - this.target[i * 3 + 1], oz = this.pos[i * 3 + 2] - this.target[i * 3 + 2];
                for (let m = o[i]; m < o[i + 1]; m++) { const j = idx[m] * 3; arr[k++] = xyz[j] + ox; arr[k++] = xyz[j + 1] + oy; arr[k++] = xyz[j + 2] + oz; }
            });
            d.needsUpdate = true;
        }
        this.dirty = false;
    }
    private build() {
        const atlas = this.atlas!, n = atlas.nodes.length;
        this.nodes = batch(this.geometries.quad, this.material(glsl.nodeVertex, glsl.nodeFragment), n, { iPos: 3, iColor: 3, iSize: 1, iState: 1, iKind: 1, iMark: 1, iAlpha: 1 }, 4);
        const size = this.nodes.attrs.iSize.array as Float32Array, kind = this.nodes.attrs.iKind.array as Float32Array, mark = this.nodes.attrs.iMark.array as Float32Array;
        atlas.nodes.forEach((x, i) => { size[i] = x.size; kind[i] = x.ghost ? 2 : x.kind === 'community' ? 1 : x.halo ? 3 : 0; mark[i] = x.status ? MARK[x.status] ?? 0 : 0; });
        const nebulaCount = atlas.groups.length + atlas.nodes.filter(x => x.kind === 'community').length;
        this.nebulae = batch(this.geometries.quad, this.material(glsl.nebulaVertex, glsl.nebulaFragment, !this.settings.light), nebulaCount, { iPos: 3, iColor: 3, iSize: 1, iAlpha: 1 }, 1);
        const e = atlas.edges.length, edgeLayout = { iA: 3, iB: 3, iCurve: 1, iCut: 2, iMin: 2 };
        this.edges = batch(this.geometries.ribbon, this.material(glsl.edgeVertex, glsl.edgeFragment, !this.settings.light), e, { ...edgeLayout, iColorA: 3, iColorB: 3, iWidth: 1, iAlpha: 1, iDash: 1 }, 2);
        this.arrows = batch(this.geometries.arrow, this.material(glsl.arrowVertex, glsl.arrowFragment, !this.settings.light), e, { ...edgeLayout, iColor: 3, iSize: 1, iAlpha: 1 }, 3);
        const curve = this.edges.attrs.iCurve.array as Float32Array, cut = this.edges.attrs.iCut.array as Float32Array, min = this.edges.attrs.iMin.array as Float32Array, dash = this.edges.attrs.iDash.array as Float32Array;
        atlas.edges.forEach((x, i) => {
            const a = atlas.nodes[this.nodeIndex.get(x.from)!], b = atlas.nodes[this.nodeIndex.get(x.to)!];
            curve[i] = .13; cut[i * 2] = a.size; cut[i * 2 + 1] = b.size;
            min[i * 2] = MIN_PX * (a.kind === 'community' ? 1.9 : 1); min[i * 2 + 1] = MIN_PX * (b.kind === 'community' ? 1.9 : 1);
            dash[i] = x.status === 'no-longer-observed' || x.status === 'observed-removal' ? 1 : 0;
        });
        for (const name of ['iCurve', 'iCut', 'iMin']) (this.arrows.attrs[name].array as Float32Array).set(this.edges.attrs[name].array as Float32Array);
        const dustCount = atlas.nodes.reduce((s, x) => s + (x.kind === 'community' ? x.members.length : 0), 0);
        if (dustCount) {
            const g = new THREE.BufferGeometry(), owner = new Int32Array(dustCount);
            let k = 0;
            atlas.nodes.forEach((x, i) => { if (x.kind === 'community') for (let m = 0; m < x.members.length; m++) owner[k++] = i; });
            g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(dustCount * 3), 3));
            g.setAttribute('aSize', new THREE.BufferAttribute(new Float32Array(dustCount).fill(2.3), 1));
            g.setAttribute('aBright', new THREE.BufferAttribute(new Float32Array(dustCount), 1));
            g.setAttribute('aTint', new THREE.BufferAttribute(new Float32Array(dustCount * 3), 3));
            const m = this.material(glsl.skyVertex, glsl.skyFragment, !this.settings.light);
            this.dust = new THREE.Points(g, m); this.dust.frustumCulled = false; this.dust.renderOrder = 2;
            this.dustOwner = owner;
        }
        this.world.add(this.nebulae.mesh, this.edges.mesh, this.arrows.mesh, this.nodes.mesh);
        if (this.dust) this.world.add(this.dust);
        this.restyle();
    }
    private tint(hex: string, out: THREE.Color) { out.set(hex); if (this.settings.light) { const h = { h: 0, s: 0, l: 0 }; out.getHSL(h); out.setHSL(h.h, Math.min(1, h.s * 1.05), h.l * .62); } return out; }
    /** Colours and emphasis. Cheap attribute writes; no geometry rebuild. */
    private restyle() {
        const atlas = this.atlas;
        if (!atlas || !this.nodes || !this.edges || !this.arrows || !this.nebulae) return;
        const light = this.settings.light, sel = this.highlight.nodes, hover = this.hovered, chosenEdge = this.highlight.edge;
        const focus = sel.size > 0 || !!chosenEdge;
        const related = new Set<string>();
        for (const e of atlas.edges) {
            if (sel.has(e.from)) related.add(e.to);
            if (sel.has(e.to)) related.add(e.from);
            if (e.key === chosenEdge) { related.add(e.from); related.add(e.to); }
            if (!focus && hover && (e.from === hover || e.to === hover)) { related.add(e.from); related.add(e.to); }
        }
        const state = this.nodes.attrs.iState.array as Float32Array, colour = this.nodes.attrs.iColor.array as Float32Array;
        atlas.nodes.forEach((x, i) => {
            this.tint(x.colour, col).toArray(colour, i * 3);
            // In the change view, unchanged files recede so observed changes stand out.
            const quiet = atlas.mode === 'delta' && (!x.status || x.status === 'unchanged');
            state[i] = x.key === hover ? 3 : sel.has(x.key) ? 4 : related.has(x.key) ? 2 : (focus || !x.relevant || quiet) ? 1 : 0;
            if (sel.has(x.key) && x.key === hover) state[i] = 4;
        });
        this.nodes.attrs.iState.needsUpdate = true; this.nodes.attrs.iColor.needsUpdate = true;
        const nc = this.nebulae.attrs.iColor.array as Float32Array;
        let k = 0;
        for (const g of atlas.groups) this.tint(g.colour, col).toArray(nc, k++ * 3);
        for (const x of atlas.nodes) if (x.kind === 'community') this.tint(x.colour, col).toArray(nc, k++ * 3);
        this.nebulae.attrs.iColor.needsUpdate = true;
        if (this.dust) {
            const tint = this.dust.geometry.getAttribute('aTint') as THREE.BufferAttribute, bright = this.dust.geometry.getAttribute('aBright') as THREE.BufferAttribute;
            for (let d = 0; d < this.dustOwner.length; d++) { const i = this.dustOwner[d]; this.tint(atlas.nodes[i].colour, col).toArray(tint.array as Float32Array, d * 3); (bright.array as Float32Array)[d] = state[i] === 1 ? .12 : light ? .55 : .5; }
            tint.needsUpdate = true; bright.needsUpdate = true;
        }
        const e = atlas.edges.length, base = Math.min(.55, Math.max(.13, .62 / Math.sqrt(Math.max(1, e) / 140)));
        const A = this.edges.attrs.iColorA.array as Float32Array, B = this.edges.attrs.iColorB.array as Float32Array, W = this.edges.attrs.iWidth.array as Float32Array, AL = this.edges.attrs.iAlpha.array as Float32Array;
        const AC = this.arrows.attrs.iColor.array as Float32Array, AS = this.arrows.attrs.iSize.array as Float32Array, AA = this.arrows.attrs.iAlpha.array as Float32Array;
        const slate = new THREE.Color(light ? '#4b5b75' : '#8296bd');
        atlas.edges.forEach((x, i) => {
            const a = atlas.nodes[this.nodeIndex.get(x.from)!], b = atlas.nodes[this.nodeIndex.get(x.to)!];
            const out = sel.has(x.from) && !sel.has(x.to), inn = sel.has(x.to) && !sel.has(x.from), inside = sel.has(x.from) && sel.has(x.to);
            const hot = x.key === chosenEdge || out || inn || inside;
            const hovered = !focus && hover !== null && (x.from === hover || x.to === hover);
            const historical = atlas.mode === 'delta' && x.status !== 'retained';
            const aggregate = x.pairs.length > 1;
            let width = aggregate ? 1.5 + Math.min(4.5, Math.log2(x.pairs.length) * .8) : 1.1 + Math.min(2.4, Math.log2(1 + x.evidence) * .3);
            let alpha = x.relevant ? base * (aggregate ? 1.25 : 1) : base * .22;
            if (atlas.mode === 'delta') { this.tint(STATUS[x.status] ?? '#a5adc0', col); col2.copy(col); if (historical) { alpha = Math.max(alpha, .8); width += .8; } else alpha *= .35; }
            else { this.tint(a.colour, col).lerp(slate, .5); this.tint(b.colour, col2).lerp(slate, .3); }
            if (hot || hovered) {
                const c = x.key === chosenEdge ? (light ? OUT_L : OUT) : inside ? (light ? INTERNAL_L : INTERNAL) : (out || (hovered && x.from === hover)) ? (light ? OUT_L : OUT) : (light ? IN_L : IN);
                col.copy(c).multiplyScalar(light ? 1 : .55); col2.copy(c);
                alpha = hot ? .95 : .75; width = Math.max(width + .6, hot ? 2.4 : 1.9);
            } else if (focus) { alpha *= .16; }
            col.toArray(A, i * 3); col2.toArray(B, i * 3); W[i] = width; AL[i] = Math.min(1, alpha);
            col2.toArray(AC, i * 3);
            const arrow = hot || hovered || historical || (e <= 180 && x.relevant && !focus);
            AS[i] = hot ? 8.5 : 6.5 + Math.min(3, width * .5); AA[i] = arrow ? Math.min(1, alpha * 1.15) : 0;
        });
        for (const name of ['iColorA', 'iColorB', 'iWidth', 'iAlpha']) this.edges.attrs[name].needsUpdate = true;
        for (const name of ['iColor', 'iSize', 'iAlpha']) this.arrows.attrs[name].needsUpdate = true;
        this.invalidate();
    }
    setHighlight(h: Highlight) { this.highlight = h; this.restyle(); }
    setHovered(key: string | null) { if (key !== this.hovered) { this.hovered = key; this.restyle(); } }

    // ── Projection, labels and picking ─────────────────────────────────────
    private project() {
        const atlas = this.atlas;
        if (!atlas) return;
        const camera = this.navigation.camera, m = new THREE.Matrix4().multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).elements;
        const p5 = camera.projectionMatrix.elements[5], W = this.width, H = this.height;
        for (let i = 0; i < atlas.nodes.length; i++) {
            const x = this.pos[i * 3], y = this.pos[i * 3 + 1], z = this.pos[i * 3 + 2];
            const cw = m[3] * x + m[7] * y + m[11] * z + m[15];
            const cx = (m[0] * x + m[4] * y + m[8] * z + m[12]) / cw, cy = (m[1] * x + m[5] * y + m[9] * z + m[13]) / cw;
            const ppu = p5 * .5 * H / cw, n = atlas.nodes[i];
            const min = MIN_PX * (n.kind === 'community' ? 1.9 : n.halo ? .75 : 1);
            this.screen[i * 4] = (cx * .5 + .5) * W; this.screen[i * 4 + 1] = (.5 - cy * .5) * H;
            this.screen[i * 4 + 2] = Math.max(n.size * ppu, min);
            this.screen[i * 4 + 3] = cw > 0 && cx > -1.2 && cx < 1.2 && cy > -1.2 && cy < 1.2 ? ppu : 0;
        }
    }
    private label(i: number) {
        let el = this.labels[i];
        if (!el) { el = this.host.ownerDocument.createElement('div'); el.className = 'gd-label'; el.appendChild(this.host.ownerDocument.createElement('span')); el.appendChild(this.host.ownerDocument.createElement('small')); this.labelLayer.appendChild(el); this.labels.push(el); }
        return el;
    }
    private drawLabels() {
        const atlas = this.atlas;
        if (!atlas) { this.labels.forEach(l => l.hidden = true); return; }
        const sel = this.highlight.nodes, focus = sel.size > 0 || !!this.highlight.edge;
        const related = new Set<string>();
        if (focus) for (const e of atlas.edges) { if (sel.has(e.from) || e.key === this.highlight.edge) related.add(e.to); if (sel.has(e.to) || e.key === this.highlight.edge) related.add(e.from); }
        type L = { x: number; y: number; text: string; count: string; cls: string; prio: number; colour: string; below: boolean };
        const out: L[] = [];
        const ppuAt = (i: number) => this.screen[i * 4 + 3];
        for (const [i, g] of atlas.groups.entries()) {
            const c = this.groupPos.subarray(i * 4, i * 4 + 4), s = this.toScreen(c[0], c[1], c[2]);
            if (!s) continue;
            const r = c[3] * s.ppu + 9 * s.ppu;
            out.push({ x: s.x, y: s.y - r - 4, text: g.label, count: String(g.members.length), cls: 'gd-label-group', prio: 2 + (g.level + 1) * .1, colour: g.colour, below: false });
        }
        atlas.nodes.forEach((n, i) => {
            const ppu = ppuAt(i);
            if (!ppu) return;
            const x = this.screen[i * 4], y = this.screen[i * 4 + 1], r = this.screen[i * 4 + 2];
            const selected = sel.has(n.key), hovered = n.key === this.hovered, near = related.has(n.key);
            let prio = -1;
            if (selected || hovered) prio = 5;
            else if (n.kind === 'community') prio = 3 + Math.min(.9, n.members.length / 200);
            else if (near) prio = 1.5;
            else if (!focus && !n.halo && ppu * 6 > 30) prio = .5 + Math.min(.4, n.size / 20);
            else if (!focus && n.halo && ppu * 6 > 60) prio = .2;
            if (prio < 0 || (!n.relevant && !selected && !hovered)) return;
            out.push({ x, y: y + r + 3, text: n.label, count: n.kind === 'community' ? String(n.members.length) : '', cls: n.kind === 'community' ? 'gd-label-community' : 'gd-label-file', prio, colour: n.colour, below: true });
            const last = out[out.length - 1];
            if (selected) last.cls += ' is-selected'; else if (hovered) last.cls += ' is-hovered'; else if (near) last.cls += ' is-related';
        });
        out.sort((a, b) => b.prio - a.prio || a.text.localeCompare(b.text));
        const placed: [number, number, number, number][] = [];
        let count = 0;
        for (const l of out) {
            if (count >= 120) break;
            const big = l.cls.includes('community') || l.cls.includes('group');
            const w = (l.text.length + (l.count ? l.count.length + 2 : 0)) * (big ? 8.4 : 7.4) + 14, h = big ? 22 : 20;
            const x0 = l.x - w / 2, y0 = l.below ? l.y : l.y - h;
            if (x0 + w < 0 || x0 > this.width || y0 + h < 0 || y0 > this.height) continue;
            if (l.prio < 5 && placed.some(([a, b, c, d]) => x0 < c && x0 + w > a && y0 < d && y0 + h > b)) continue;
            placed.push([x0, y0, x0 + w, y0 + h]);
            const el = this.label(count++);
            el.hidden = false; el.className = 'gd-label ' + l.cls;
            el.style.transform = `translate(${Math.round(x0)}px,${Math.round(y0)}px)`;
            el.style.setProperty('--gd-tint', l.colour);
            (el.firstChild as HTMLElement).textContent = l.text;
            (el.lastChild as HTMLElement).textContent = l.count;
        }
        for (let i = count; i < this.labels.length; i++) this.labels[i].hidden = true;
    }
    private toScreen(x: number, y: number, z: number, cull = true) {
        const v = new THREE.Vector3(x, y, z).applyMatrix4(this.navigation.camera.matrixWorldInverse), c = v.clone().applyMatrix4(this.navigation.camera.projectionMatrix);
        const w = this.navigation.camera instanceof THREE.PerspectiveCamera ? -v.z : 1;
        if (w <= 0 || (cull && (c.x < -1.3 || c.x > 1.3 || c.y < -1.3 || c.y > 1.3))) return null;
        return { x: (c.x * .5 + .5) * this.width, y: (.5 - c.y * .5) * this.height, ppu: this.navigation.camera.projectionMatrix.elements[5] * .5 * this.height / w };
    }
    private local(e: { clientX: number; clientY: number }) { const r = this.canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] as const; }
    pickNode(x: number, y: number): Representative | null {
        const atlas = this.atlas;
        if (!atlas) return null;
        let best = -1, score = 8;
        for (let i = 0; i < atlas.nodes.length; i++) {
            if (!this.screen[i * 4 + 3]) continue;
            // Distance outside the rendered core, with the size advantage capped so large
            // neighbours do not swallow small overlapping files; dimmed nodes yield to relevant ones.
            const d = Math.hypot(this.screen[i * 4] - x, this.screen[i * 4 + 1] - y) - Math.min(this.screen[i * 4 + 2], 6);
            const s = d + (atlas.nodes[i].relevant ? 0 : 2);
            if (s < score) { score = s; best = i; }
        }
        return best >= 0 ? atlas.nodes[best] : null;
    }
    private pickEdge(x: number, y: number): VisibleEdge | null {
        const atlas = this.atlas;
        if (!atlas) return null;
        const cam = this.navigation.camera, view = cam.matrixWorldInverse, proj = cam.projectionMatrix;
        const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), P = new THREE.Vector3();
        let best: VisibleEdge | null = null, dist = 6;
        const sp = (v: THREE.Vector3) => { const c = v.clone().applyMatrix4(proj); return [(c.x * .5 + .5) * this.width, (.5 - c.y * .5) * this.height] as const; };
        for (const e of atlas.edges) {
            const a = this.nodeIndex.get(e.from)!, b = this.nodeIndex.get(e.to)!;
            A.fromArray(this.pos, a * 3).applyMatrix4(view); B.fromArray(this.pos, b * 3).applyMatrix4(view);
            const d = B.clone().sub(A), len = d.length(), n = Math.hypot(d.x, d.y) > 1e-5 ? new THREE.Vector2(-d.y, d.x).normalize() : new THREE.Vector2(0, 1);
            C.copy(A).add(B).multiplyScalar(.5).add(new THREE.Vector3(n.x, n.y, 0).multiplyScalar(len * .13));
            let prev = sp(A);
            for (let s = 1; s <= 10; s++) {
                const t = s / 10, u = 1 - t;
                P.copy(A).multiplyScalar(u * u).addScaledVector(C, 2 * u * t).addScaledVector(B, t * t);
                const q = sp(P), dx = q[0] - prev[0], dy = q[1] - prev[1], k = Math.max(0, Math.min(1, ((x - prev[0]) * dx + (y - prev[1]) * dy) / Math.max(1e-6, dx * dx + dy * dy)));
                const dd = Math.hypot(x - prev[0] - k * dx, y - prev[1] - k * dy);
                if (dd < dist) { dist = dd; best = e; }
                prev = q;
            }
        }
        return best;
    }
    pick(x: number, y: number, edges = true): Pick | null {
        const n = this.pickNode(x, y);
        if (n) return { kind: 'node', value: n };
        const e = edges ? this.pickEdge(x, y) : null;
        return e ? { kind: 'edge', value: e } : null;
    }
    private pointerDown = (e: PointerEvent) => {
        if (e.button !== 0) return;
        const [x, y] = this.local(e), node = this.pickNode(x, y);
        const origin = node ? new THREE.Vector3().fromArray(this.pos, this.nodeIndex.get(node.key)! * 3) : new THREE.Vector3();
        const normal = new THREE.Vector3(0, 0, -1).applyQuaternion(this.navigation.camera.quaternion);
        this.pointer = { x, y, id: e.pointerId, node, dragging: false, origin, plane: new THREE.Plane().setFromNormalAndCoplanarPoint(normal, origin) };
        if (node) { this.navigation.controls.enabled = false; this.canvas.setPointerCapture(e.pointerId); }
    };
    private worldAt(x: number, y: number, plane: THREE.Plane) {
        const ray = new THREE.Raycaster();
        ray.setFromCamera(new THREE.Vector2(x / this.width * 2 - 1, 1 - y / this.height * 2), this.navigation.camera);
        return ray.ray.intersectPlane(plane, new THREE.Vector3());
    }
    private pointerMove = (e: PointerEvent) => {
        const [x, y] = this.local(e), p = this.pointer;
        if (p && p.id === e.pointerId) {
            if (p.node && !p.dragging && Math.hypot(x - p.x, y - p.y) > 4) { p.dragging = true; this.canvas.classList.add('is-dragging'); this.hooks.drag('start', p.node, [0, 0, 0]); }
            if (p.node && p.dragging) { const w = this.worldAt(x, y, p.plane); if (w) this.hooks.drag('move', p.node, w.sub(p.origin).toArray() as Vec); }
            return;
        }
        if (e.buttons) return;
        this.hoverAt = [x, y];
        if (!this.hoverTimer) this.hoverTimer = window.setTimeout(this.hoverTick, 32);
    };
    private hoverTick = () => {
        this.hoverTimer = 0;
        if (!this.hoverAt || this.closed) return;
        const [x, y] = this.hoverAt, p = this.pick(x, y, (this.atlas?.edges.length ?? 0) <= 2500);
        this.canvas.style.cursor = p ? 'pointer' : '';
        const key = p?.kind === 'node' ? p.value.key : null;
        this.setHovered(key);
        this.hooks.hover(p, x, y);
    };
    private pointerUp = (e: PointerEvent) => {
        const p = this.pointer;
        this.pointer = null;
        this.navigation.controls.enabled = true;
        if (!p || p.id !== e.pointerId) return;
        if (this.canvas.hasPointerCapture(e.pointerId)) this.canvas.releasePointerCapture(e.pointerId);
        this.canvas.classList.remove('is-dragging');
        if (p.dragging && p.node) { this.hooks.drag('end', p.node, [0, 0, 0]); return; }
        const [x, y] = this.local(e);
        if (e.type === 'pointerup' && Math.hypot(x - p.x, y - p.y) < 5) this.hooks.click(p.node ? { kind: 'node', value: p.node } : this.pick(x, y), e);
    };
    private pointerLeave = () => { this.hoverAt = null; this.setHovered(null); this.hooks.hover(null, 0, 0); };
    private doubleClick = (e: MouseEvent) => { const [x, y] = this.local(e); this.hooks.dblclick(this.pick(x, y, false)); };
    private key = (e: KeyboardEvent) => {
        const n = this.navigation, keys: Record<string, () => void> = { '+': () => n.zoom(1.25), '=': () => n.zoom(1.25), '-': () => n.zoom(.8), ArrowLeft: () => n.pan(-.08, 0), ArrowRight: () => n.pan(.08, 0), ArrowUp: () => n.pan(0, .08), ArrowDown: () => n.pan(0, -.08), Home: () => this.fit() };
        if (keys[e.key]) { e.preventDefault(); keys[e.key](); this.invalidate(); }
    };

    // ── Camera helpers ─────────────────────────────────────────────────────
    /** Bounding sphere over displayed nodes (or the given keys). */
    bounds(keys?: Iterable<string>): { centre: Vec; radius: number } | null {
        const atlas = this.atlas;
        if (!atlas) return null;
        const pts: number[] = [];
        const add = (i: number) => { pts.push(i); };
        if (keys) for (const k of keys) { const i = this.nodeIndex.get(k); if (i !== undefined) add(i); }
        else atlas.nodes.forEach((n, i) => { if (!n.halo || atlas.nodes.every(m => m.halo)) add(i); });
        if (!pts.length) return null;
        const box = new THREE.Box3();
        for (const i of pts) { const r = Math.max(this.extent[i], atlas.nodes[i].size); box.expandByPoint(new THREE.Vector3(this.target[i * 3] - r, this.target[i * 3 + 1] - r, this.target[i * 3 + 2])); box.expandByPoint(new THREE.Vector3(this.target[i * 3] + r, this.target[i * 3 + 1] + r, this.target[i * 3 + 2])); }
        const s = box.getBoundingSphere(new THREE.Sphere());
        return { centre: s.center.toArray() as Vec, radius: s.radius };
    }
    /** Bounding sphere of explicit files in one observation (independent of the cut). */
    fileBounds(side: Side, ids: Iterable<string>) {
        const s = this.sources[side];
        if (!s) return null;
        const box = new THREE.Box3();
        let any = false;
        for (const id of ids) { const i = s.index.get(id); if (i === undefined) continue; any = true; box.expandByPoint(new THREE.Vector3().fromArray(s.xyz, i * 3)); }
        if (!any) return null;
        const sp = box.getBoundingSphere(new THREE.Sphere());
        return { centre: sp.center.toArray() as Vec, radius: sp.radius + 6 };
    }
    fit(animate = true) { const b = this.bounds(); if (b) this.navigation.focus(b.centre, b.radius, animate); this.invalidate(); }
    focus(b: { centre: Vec; radius: number } | null, animate = true, offsetPx = 0) { if (b) this.navigation.focus(b.centre, Math.max(b.radius, 14), animate, offsetPx); this.invalidate(); }
    /** Screen radius (CSS px) of each visible community, for semantic zoom. */
    communityScreens(): { key: string; px: number; onScreen: boolean }[] {
        const atlas = this.atlas;
        if (!atlas) return [];
        // Size is measured even when the centre is off screen; "on screen" means the territory intersects the view.
        const measure = (key: string, x: number, y: number, z: number, r: number) => {
            const s = this.toScreen(x, y, z, false);
            if (!s) return { key, px: 0, onScreen: false };
            const px = r * s.ppu;
            return { key, px, onScreen: s.x + px > 0 && s.x - px < this.width && s.y + px > 0 && s.y - px < this.height };
        };
        const out = atlas.nodes.flatMap((n, i) => n.kind === 'community' ? [measure(n.key, this.target[i * 3], this.target[i * 3 + 1], this.target[i * 3 + 2], this.extent[i])] : []);
        atlas.groups.forEach((g, i) => out.push(measure(g.key, this.groupPos[i * 4], this.groupPos[i * 4 + 1], this.groupPos[i * 4 + 2], this.groupPos[i * 4 + 3])));
        return out;
    }
    diagnostics() { const i = this.renderer.info; return { 'Draw calls (last frame)': i.render.calls, Triangles: i.render.triangles, 'GPU geometries': i.memory.geometries, 'GPU textures': i.memory.textures, 'Visible nodes': this.atlas?.nodes.length ?? 0, 'Visible connections': this.atlas?.edges.length ?? 0, 'Device pixel ratio': this.renderer.getPixelRatio(), 'Canvas (CSS px)': `${this.width} × ${this.height}`, 'Render loop active': this.frame ? 'yes' : 'no (idle)', WebGL: this.renderer.capabilities.isWebGL2 ? '2' : '1' }; }
    private contextLost = (e: Event) => { e.preventDefault(); this.lost = true; if (this.frame) cancelAnimationFrame(this.frame); this.frame = 0; this.hooks.failure('The graphics context was lost. The map will return when the GPU recovers, or reload the Observatory.'); };
    private contextRestored = () => { if (this.closed) return; this.lost = false; if (this.atlas) this.setAtlas(this.atlas, this.sources); this.invalidate(); };
    private disposeBatches() {
        for (const b of [this.nodes, this.nebulae, this.edges, this.arrows]) if (b) { this.world.remove(b.mesh); b.geometry.dispose(); }
        if (this.dust) { this.world.remove(this.dust); this.dust.geometry.dispose(); }
        for (const m of this.materials) m.dispose();
        this.materials = []; this.nodes = this.nebulae = this.edges = this.arrows = null; this.dust = null;
    }
    dispose() {
        if (this.closed) return;
        this.closed = true;
        if (this.frame) cancelAnimationFrame(this.frame);
        if (this.hoverTimer) clearTimeout(this.hoverTimer);
        this.resizeObserver.disconnect();
        this.navigation.dispose();
        for (const [type, fn] of [['pointerdown', this.pointerDown], ['pointermove', this.pointerMove], ['pointerup', this.pointerUp], ['pointercancel', this.pointerUp], ['pointerleave', this.pointerLeave], ['dblclick', this.doubleClick], ['keydown', this.key], ['webglcontextlost', this.contextLost], ['webglcontextrestored', this.contextRestored]] as const) this.canvas.removeEventListener(type, fn as EventListener);
        this.disposeBatches();
        for (const g of Object.values(this.geometries)) g.dispose();
        this.stars.geometry.dispose(); this.skyMaterial.dispose(); this.backdrop.geometry.dispose(); this.backdropMaterial.dispose();
        this.renderer.dispose(); this.renderer.forceContextLoss();
        this.canvas.remove(); this.labelLayer.remove();
        this.atlas = null; this.sources = {};
    }
}
