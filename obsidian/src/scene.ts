import * as THREE from 'three';
import { Navigation } from './navigation';
import { FrameLoop } from './frame';
import type { Atlas, Group, Representative, VisibleEdge, Vec } from './atlas';
import type { Side } from './artifacts';
import * as glsl from './shaders';
import { communitySize } from './atlas';
import { MIN_CORE_PX, coreMinimum, coreRadiusPx, communityCap, type CommunityScreen } from './semantic-zoom';
import { compactName, placeLabels, regionalLabels, type Rect, type Segment, type Candidate, type Placement } from './labels';
export type Pick = { kind: 'node'; value: Representative } | { kind: 'edge'; value: VisibleEdge };
export type Settings = { light: boolean; glow: boolean; reduced: boolean; quality: number; stars: boolean };
/** Live file coordinates for one observation, owned by the layout model. */
export type Source = { index: Map<string, number>; xyz: Float32Array };
export type Highlight = { nodes: Set<string>; edges: Set<string> };
export interface Hooks {
    frame(now: number): boolean;
    click(p: Pick | null, e: PointerEvent): void;
    dblclick(p: Pick | null): void;
    hover(p: Pick | null, x: number, y: number): void;
    drag(phase: 'start' | 'move' | 'end', node: Representative, delta: Vec): void;
    camera(): void;
    semantic(): void;
    failure(message: string): void;
}
const GLOW_EXTENT = 3.4, TRANSITION = 180;
const OUT = new THREE.Color('#ffc46b'), IN = new THREE.Color('#62d6ff'), INTERNAL = new THREE.Color('#f2f5ff');
const OUT_L = new THREE.Color('#b86e00'), IN_L = new THREE.Color('#0077a8'), INTERNAL_L = new THREE.Color('#27344d');
const STATUS: Record<string, string> = { 'observed-addition': '#69dfb0', 'observed-removal': '#e6aa72', 'no-longer-observed': '#b4bac9', 'composition-changed': '#c8a3ed', retained: '#5d7190' };
const MARK: Record<string, number> = { added: 1, removed: 2, modified: 3, 'relocation-candidate': 3, ambiguous: 3, 'unknown-content': 3 };
const ease = (p: number) => 1 - Math.pow(1 - p, 3);
const col = new THREE.Color(), col2 = new THREE.Color();
type Batch = { mesh: THREE.Mesh; geometry: THREE.InstancedBufferGeometry; attrs: Record<string, THREE.InstancedBufferAttribute> };
function batch(base: THREE.BufferGeometry, material: THREE.ShaderMaterial, count: number, layout: Record<string, number>, order: number): Batch {
    const geometry = new THREE.InstancedBufferGeometry();
    // Three.js disposes GPU buffers by attribute identity. Each independently
    // resized batch must own its index and position buffers, even for the same
    // quad template; disposing a nebula must not invalidate the node VAO.
    geometry.setIndex(base.index?.clone() ?? null);
    geometry.setAttribute('position', base.getAttribute('position').clone());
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
    private labels = new Map<string, HTMLDivElement>();
    private labelPlacements = new Map<string, Placement>();
    private labelMeasures = new Map<string, {w:number;h:number}>();
    private regionLabels = new Set<string>();
    private labelLeaders: SVGPathElement;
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
    private semanticDirty = true;
    private get shortSide() { return Math.min(this.width, this.height); }
    private nodes: Batch | null = null;
    private nebulae: Batch | null = null;
    private edges: Batch | null = null;
    private arrows: Batch | null = null;
    private dust: THREE.Points | null = null;
    private dustOwner = new Int32Array(0);
    private materials: THREE.ShaderMaterial[] = [];
    private geometries = { quad: quad(), ribbon: ribbon(), arrow: arrowShape() };
    private highlight: Highlight = { nodes: new Set(), edges: new Set() };
    private hovered: string | null = null;
    private adjacency = new Map<string, number[]>();
    private related = new Set<string>();
    private arrowEdges = new Set<number>();
    private frames = new FrameLoop(now => this.loop(now));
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
        this.renderer.info.autoReset = false;
        this.canvas = this.renderer.domElement;
        this.canvas.tabIndex = 0;
        this.canvas.className = 'gd-canvas';
        this.canvas.setAttribute('aria-label', 'Architecture map. Use the sidebar or search for keyboard navigation.');
        host.appendChild(this.canvas);
        this.labelLayer = host.ownerDocument.createElement('div');
        this.labelLayer.className = 'gd-labels';
        this.labelLayer.setAttribute('aria-hidden', 'true');
        host.appendChild(this.labelLayer);
        const leaders = host.ownerDocument.createElementNS('http://www.w3.org/2000/svg', 'svg');
        leaders.setAttribute('class', 'gd-label-leaders');
        this.labelLeaders = host.ownerDocument.createElementNS('http://www.w3.org/2000/svg', 'path');
        leaders.appendChild(this.labelLeaders); this.labelLayer.appendChild(leaders);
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
        this.resizeObserver.observe(this.canvas);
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
        const themeChanged = settings.light !== this.settings.light;
        const motionChanged = settings.reduced !== this.settings.reduced;
        this.settings = settings;
        const light = settings.light, u = this.backdropMaterial.uniforms;
        (u.uTop.value as THREE.Color).set(light ? '#f7f9fc' : '#0b1430');
        (u.uBottom.value as THREE.Color).set(light ? '#e4e9f1' : '#02040b');
        (u.uHazeA.value as THREE.Color).set(light ? '#000000' : '#21164f').multiplyScalar(light ? 0 : .55);
        (u.uHazeB.value as THREE.Color).set(light ? '#000000' : '#073443').multiplyScalar(light ? 0 : .5);
        this.stars.visible = settings.stars && !light;
        for (const m of this.materials) if (m.uniforms.uLight) m.uniforms.uLight.value = light ? 1 : 0;
        for (const m of this.materials) { if (m.uniforms.uGlow) m.uniforms.uGlow.value = settings.glow ? .42 : 0; if (m.uniforms.uGlowExtent) m.uniforms.uGlowExtent.value = settings.glow ? GLOW_EXTENT : 2; }
        this.resize();
        if (themeChanged) for (const mesh of [this.nebulae?.mesh, this.edges?.mesh, this.arrows?.mesh, this.dust]) {
            if (mesh) { const material = mesh.material as THREE.ShaderMaterial; material.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending; }
        }
        if (themeChanged || motionChanged) this.dirty = true;
        if (this.atlas) this.restyle(undefined, true);
    }
    resize() {
        if (this.closed) return;
        this.width = Math.max(1, this.canvas.clientWidth); this.height = Math.max(1, this.canvas.clientHeight);
        const ratio = Math.max(.75, Math.min(this.host.ownerDocument.defaultView?.devicePixelRatio ?? 1, this.settings.quality));
        if (this.renderer.getPixelRatio() !== ratio) this.renderer.setPixelRatio(ratio);
        const size = this.renderer.getSize(new THREE.Vector2());
        if (size.x !== this.width || size.y !== this.height) this.renderer.setSize(this.width, this.height, false);
        this.navigation.resize(this.width, this.height);
        this.skyCamera.aspect = this.width / this.height; this.skyCamera.updateProjectionMatrix();
        this.backdropMaterial.uniforms.uAspect.value = this.width / this.height;
        this.skyMaterial.uniforms.uRatio.value = ratio;
        for (const m of this.materials) { m.uniforms.uViewport?.value.set(this.width * ratio, this.height * ratio); if (m.uniforms.uRatio) m.uniforms.uRatio.value = ratio; if (m.uniforms.uCommunityCap) m.uniforms.uCommunityCap.value = communityCap(this.shortSide); }
        this.invalidateSemantic();
    }
    private material(vertexShader: string, fragmentShader: string, additive = false) {
        const ratio = this.renderer.getPixelRatio();
        const m = new THREE.ShaderMaterial({ vertexShader, fragmentShader, side: THREE.DoubleSide, transparent: true, depthTest: false, depthWrite: false, premultipliedAlpha: true, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending, uniforms: { uViewport: { value: new THREE.Vector2(this.width * ratio, this.height * ratio) }, uRatio: { value: ratio }, uMinPx: { value: MIN_CORE_PX }, uCommunityCap: { value: communityCap(this.shortSide) }, uGlowExtent: { value: this.settings.glow ? GLOW_EXTENT : 2 }, uGlow: { value: this.settings.glow ? .42 : 0 }, uLight: { value: this.settings.light ? 1 : 0 } } });
        this.materials.push(m);
        return m;
    }
    invalidate = () => { if (!this.closed && !this.lost) this.frames.request(); };
    invalidateSemantic() { this.semanticDirty = true; this.invalidate(); }
    private cameraChanged = () => { this.clearHover(); this.invalidateSemantic(); this.hooks.camera(); };
    private loop = (now: number) => {
        if (this.closed || this.lost) return false;
        let active = false;
        if (this.hooks.frame(now)) { this.dirty = true; this.semanticDirty = true; active = true; }
        if (this.navigation.update(now)) { this.semanticDirty = true; active = true; }
        if (this.semanticDirty) {
            this.semanticDirty = false;
            this.navigation.camera.updateMatrixWorld();
            this.hooks.semantic();
        }
        const transitioning = this.atlas !== null && Number.isFinite(this.transitionStart);
        if (transitioning) active = true;
        if (this.dirty || transitioning) this.updatePositions(now);
        this.render();
        return active && !this.closed && !this.lost;
    };
    private render() {
        const camera = this.navigation.camera;
        camera.updateMatrixWorld();
        this.skyCamera.quaternion.copy(this.navigation.spatial ? this.navigation.perspective.quaternion : new THREE.Quaternion());
        this.skyCamera.updateMatrixWorld();
        this.renderer.info.reset();
        this.renderer.clear();
        this.renderer.render(this.sky, this.skyCamera);
        this.renderer.render(this.world, camera);
        this.project();
        this.drawLabels();
    }

    // ── Atlas and positions ────────────────────────────────────────────────
    setAtlas(atlas: Atlas, sources: Partial<Record<Side, Source>>, highlight = this.highlight) {
        const previous = this.atlas, prevPos = this.pos, prevIndex = this.nodeIndex, prevFade = this.fade;
        const now = performance.now();
        const previousT = this.settings.reduced ? 1 : ease(Math.min(1, Math.max(0, (now - this.transitionStart) / TRANSITION)));
        const prevOwner = new Map<string, number>();
        if (previous) previous.nodes.forEach((n, i) => { for (const m of n.members) prevOwner.set(n.side + m, i); });
        this.atlas = atlas; this.sources = sources; this.highlight = highlight;
        this.regionLabels = regionalLabels(atlas.groups, atlas.nodes.filter(n => n.kind === 'file'));
        this.hovered = null; this.adjacency.clear(); this.arrowEdges.clear();
        atlas.edges.forEach((edge, i) => { for (const key of [edge.from, edge.to]) { const entries = this.adjacency.get(key) ?? []; entries.push(i); this.adjacency.set(key, entries); } });
        const validLabels = new Set([...atlas.nodes, ...atlas.groups].map(x => x.key));
        for (const [key, label] of this.labels) if (!validLabels.has(key)) { label.remove(); this.labels.delete(key); }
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
        // Start from the currently displayed coordinates, including interrupted
        // transitions. A collapsing representative starts at the weighted
        // centroid of its former representatives, not an arbitrary first file.
        atlas.nodes.forEach((x, i) => {
            const same = prevIndex.get(x.key);
            if (same !== undefined && previous?.nodes[same].side === x.side) {
                this.from.set(prevPos.subarray(same * 3, same * 3 + 3), i * 3);
                this.fade[i] = prevFade[same] + (1 - prevFade[same]) * previousT;
                return;
            }
            let count = 0, cx = 0, cy = 0, cz = 0;
            for (const m of x.members) {
                const owner = prevOwner.get(x.side + m);
                if (owner === undefined) continue;
                cx += prevPos[owner * 3]; cy += prevPos[owner * 3 + 1]; cz += prevPos[owner * 3 + 2]; count++;
            }
            if (count) { this.from.set([cx / count, cy / count, cz / count], i * 3); this.fade[i] = .15; }
            else { this.from.set(this.target.subarray(i * 3, i * 3 + 3), i * 3); this.fade[i] = previous ? 0 : 1; }
        });
        this.transitionStart = previous && !this.settings.reduced ? now : -Infinity;
        this.build();
        this.dirty = true;
        this.updatePositions(now);
        this.invalidateSemantic();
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
    positionsChanged() { this.dirty = true; this.invalidateSemantic(); }
    private updatePositions(now: number) {
        const atlas = this.atlas;
        if (!atlas || !this.nodes) return;
        if (this.dirty) this.computeTargets();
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
            this.edges.attrs.iA.needsUpdate = true; this.edges.attrs.iB.needsUpdate = true;
            this.updateArrows();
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
        if (p >= 1) this.transitionStart = -Infinity;
        this.dirty = false;
    }
    private ensureBatch(current: Batch | null, base: THREE.BufferGeometry, vertex: string, fragment: string, count: number, attrs: Record<string, number>, order: number, additive = false): Batch {
        if (current && Object.values(current.attrs)[0].count >= count) { current.geometry.instanceCount = count; return current; }
        const material = current ? current.mesh.material as THREE.ShaderMaterial : this.material(vertex, fragment, additive);
        if (current) { this.world.remove(current.mesh); current.geometry.dispose(); }
        const capacity = Math.max(1, count, current ? Object.values(current.attrs)[0].count * 2 : count);
        const next = batch(base, material, capacity, attrs, order);
        next.geometry.instanceCount = count;
        this.world.add(next.mesh);
        return next;
    }
    private build() {
        const atlas = this.atlas!, n = atlas.nodes.length;
        this.nodes = this.ensureBatch(this.nodes, this.geometries.quad, glsl.nodeVertex, glsl.nodeFragment, n, { iPos: 3, iColor: 3, iSize: 1, iState: 1, iKind: 1, iMark: 1, iAlpha: 1 }, 4);
        const size = this.nodes.attrs.iSize.array as Float32Array, kind = this.nodes.attrs.iKind.array as Float32Array, mark = this.nodes.attrs.iMark.array as Float32Array;
        atlas.nodes.forEach((x, i) => { size[i] = x.size; kind[i] = x.ghost ? 2 : x.kind === 'community' ? 1 : x.halo ? 3 : 0; mark[i] = x.status ? MARK[x.status] ?? 0 : 0; });
        const nebulaCount = atlas.groups.length + atlas.nodes.filter(x => x.kind === 'community').length;
        this.nebulae = this.ensureBatch(this.nebulae, this.geometries.quad, glsl.nebulaVertex, glsl.nebulaFragment, nebulaCount, { iPos: 3, iColor: 3, iSize: 1, iAlpha: 1, iCollapsed: 1 }, 1, !this.settings.light);
        const collapsed = this.nebulae.attrs.iCollapsed.array as Float32Array;
        collapsed.fill(0, 0, atlas.groups.length); collapsed.fill(1, atlas.groups.length, nebulaCount);
        this.nebulae.attrs.iCollapsed.needsUpdate = true;
        const e = atlas.edges.length, edgeLayout = { iA: 3, iB: 3, iCurve: 1, iCut: 2, iMin: 2, iCommunity: 2 };
        this.edges = this.ensureBatch(this.edges, this.geometries.ribbon, glsl.edgeVertex, glsl.edgeFragment, e, { ...edgeLayout, iColorA: 3, iColorB: 3, iWidth: 1, iAlpha: 1, iDash: 1 }, 2, !this.settings.light);
        this.arrows = this.ensureBatch(this.arrows, this.geometries.arrow, glsl.arrowVertex, glsl.arrowFragment, e, { ...edgeLayout, iColor: 3, iSize: 1, iAlpha: 1 }, 3, !this.settings.light);
        const curve = this.edges.attrs.iCurve.array as Float32Array, cut = this.edges.attrs.iCut.array as Float32Array, min = this.edges.attrs.iMin.array as Float32Array, community = this.edges.attrs.iCommunity.array as Float32Array, dash = this.edges.attrs.iDash.array as Float32Array;
        atlas.edges.forEach((x, i) => {
            const a = atlas.nodes[this.nodeIndex.get(x.from)!], b = atlas.nodes[this.nodeIndex.get(x.to)!];
            curve[i] = .13; cut[i * 2] = a.size; cut[i * 2 + 1] = b.size;
            min[i * 2] = coreMinimum(a.kind === 'community', a.halo && !a.ghost); min[i * 2 + 1] = coreMinimum(b.kind === 'community', b.halo && !b.ghost);
            community[i * 2] = a.kind === 'community' ? 1 : 0; community[i * 2 + 1] = b.kind === 'community' ? 1 : 0;
            dash[i] = x.status === 'no-longer-observed' || x.status === 'observed-removal' ? 1 : 0;
        });
        for (const name of ['iSize', 'iKind', 'iMark']) this.nodes.attrs[name].needsUpdate = true;
        for (const name of ['iCurve', 'iCut', 'iMin', 'iCommunity', 'iDash']) this.edges.attrs[name].needsUpdate = true;
        const dustCount = atlas.nodes.reduce((s, x) => s + (x.kind === 'community' ? x.members.length : 0), 0);
        this.dustOwner = new Int32Array(dustCount);
        let k = 0;
        atlas.nodes.forEach((x, i) => { if (x.kind === 'community') for (let m = 0; m < x.members.length; m++) this.dustOwner[k++] = i; });
        if (dustCount && (!this.dust || this.dust.geometry.getAttribute('position').count < dustCount)) {
            const capacity = Math.max(dustCount, (this.dust?.geometry.getAttribute('position').count ?? 0) * 2);
            const g = new THREE.BufferGeometry();
            g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(capacity * 3), 3));
            g.setAttribute('aSize', new THREE.BufferAttribute(new Float32Array(capacity).fill(2.3), 1));
            g.setAttribute('aBright', new THREE.BufferAttribute(new Float32Array(capacity), 1));
            g.setAttribute('aTint', new THREE.BufferAttribute(new Float32Array(capacity * 3), 3));
            if (this.dust) { this.dust.geometry.dispose(); this.dust.geometry = g; }
            else {
                this.dust = new THREE.Points(g, this.material(glsl.skyVertex, glsl.skyFragment, !this.settings.light));
                this.dust.frustumCulled = false; this.dust.renderOrder = 2; this.world.add(this.dust);
            }
        }
        if (this.dust) this.dust.geometry.setDrawRange(0, dustCount);
        this.restyle(undefined, true);
    }
    private tint(hex: string, out: THREE.Color) { out.set(hex); if (this.settings.light) { const h = { h: 0, s: 0, l: 0 }; out.getHSL(h); out.setHSL(h.h, Math.min(1, h.s * 1.05), h.l * .62); } return out; }
    /** Colours and emphasis. Cheap attribute writes; no geometry rebuild. */
    private restyle(previousHover?: string | null, staticStyle = false) {
        const atlas = this.atlas;
        if (!atlas || !this.nodes || !this.edges || !this.arrows || !this.nebulae) return;
        const light = this.settings.light, sel = this.highlight.nodes, hover = this.hovered, chosenEdges = this.highlight.edges;
        const focus = sel.size > 0 || chosenEdges.size > 0;
        const partial = previousHover !== undefined;
        const affected = new Set<number>(), affectedEdges = new Set<number>();
        if (partial) for (const key of [previousHover, hover]) {
            if (!key) continue;
            const i = this.nodeIndex.get(key); if (i !== undefined) affected.add(i);
            if (!focus) for (const j of this.adjacency.get(key) ?? []) {
                affectedEdges.add(j); const edge = atlas.edges[j]; affected.add(this.nodeIndex.get(edge.from)!); affected.add(this.nodeIndex.get(edge.to)!);
            }
        }
        if (!partial) {
            this.related = new Set<string>();
            for (const e of atlas.edges) {
                if (sel.has(e.from)) this.related.add(e.to);
                if (sel.has(e.to)) this.related.add(e.from);
                if (chosenEdges.has(e.key)) { this.related.add(e.from); this.related.add(e.to); }
            }
        }
        if (!focus) {
            this.related = new Set<string>();
            if (hover) for (const i of this.adjacency.get(hover) ?? []) { const e = atlas.edges[i]; this.related.add(e.from); this.related.add(e.to); }
        }
        const related = this.related;
        const stateAttr = this.nodes.attrs.iState, state = stateAttr.array as Float32Array, colour = this.nodes.attrs.iColor.array as Float32Array;
        const nodeStyle = (x: Representative, i: number) => {
            if (staticStyle) this.tint(x.colour, col).toArray(colour, i * 3);
            // In the change view, unchanged files recede so observed changes stand out.
            const quiet = atlas.mode === 'delta' && (!x.status || x.status === 'unchanged');
            state[i] = x.key === hover ? 3 : sel.has(x.key) ? 4 : related.has(x.key) ? 2 : (focus || !x.relevant || quiet) ? 1 : 0;
            if (sel.has(x.key) && x.key === hover) state[i] = 4;
        };
        if (partial) for (const i of affected) { nodeStyle(atlas.nodes[i], i); stateAttr.addUpdateRange(i, 1); }
        else { stateAttr.clearUpdateRanges(); atlas.nodes.forEach(nodeStyle); }
        if (!partial || affected.size) stateAttr.needsUpdate = true;
        if (staticStyle) {
            this.nodes.attrs.iColor.needsUpdate = true;
            const nc = this.nebulae.attrs.iColor.array as Float32Array;
            let k = 0;
            for (const g of atlas.groups) this.tint(g.colour, col).toArray(nc, k++ * 3);
            for (const x of atlas.nodes) if (x.kind === 'community') this.tint(x.colour, col).toArray(nc, k++ * 3);
            this.nebulae.attrs.iColor.needsUpdate = true;
        }
        if (this.dust) {
            const tint = this.dust.geometry.getAttribute('aTint') as THREE.BufferAttribute, bright = this.dust.geometry.getAttribute('aBright') as THREE.BufferAttribute;
            let changed = false;
            for (let d = 0; d < this.dustOwner.length; d++) {
                const i = this.dustOwner[d];
                if (staticStyle) this.tint(atlas.nodes[i].colour, col).toArray(tint.array as Float32Array, d * 3);
                if (!partial || affected.has(i)) { const value = state[i] === 1 ? .12 : light ? .55 : .5; if ((bright.array as Float32Array)[d] !== Math.fround(value)) { (bright.array as Float32Array)[d] = value; changed = true; } }
            }
            if (staticStyle) tint.needsUpdate = true;
            if (changed || staticStyle) bright.needsUpdate = true;
        }
        const e = atlas.edges.length, base = Math.min(.55, Math.max(.13, .62 / Math.sqrt(Math.max(1, e) / 140)));
        const A = this.edges.attrs.iColorA.array as Float32Array, B = this.edges.attrs.iColorB.array as Float32Array, W = this.edges.attrs.iWidth.array as Float32Array, AL = this.edges.attrs.iAlpha.array as Float32Array;
        const slate = new THREE.Color(light ? '#4b5b75' : '#8296bd');
        const integration = new THREE.Color(light ? '#087d73' : '#2dd4bf');
        const edgeStyle = (x: VisibleEdge, i: number) => {
            const a = atlas.nodes[this.nodeIndex.get(x.from)!], b = atlas.nodes[this.nodeIndex.get(x.to)!];
            const out = sel.has(x.from) && !sel.has(x.to), inn = sel.has(x.to) && !sel.has(x.from), inside = sel.has(x.from) && sel.has(x.to);
            const hot = chosenEdges.has(x.key) || out || inn || inside;
            const hovered = !focus && hover !== null && (x.from === hover || x.to === hover);
            const historical = atlas.mode === 'delta' && x.status !== 'retained';
            const aggregate = x.pairs.length > 1;
            let width = aggregate ? 1.5 + Math.min(4.5, Math.log2(x.pairs.length) * .8) : 1.1 + Math.min(2.4, Math.log2(1 + x.evidence) * .3);
            let alpha = x.relevant ? base * (aggregate ? 1.25 : 1) : base * .22;
            if (atlas.mode === 'delta') { this.tint(STATUS[x.status] ?? '#a5adc0', col); col2.copy(col); if (historical) { alpha = Math.max(alpha, .8); width += .8; } else alpha *= .35; }
            else if (x.boundary) { col.copy(integration); col2.copy(integration); alpha = Math.max(alpha, x.relevant ? .62 : .16); width += .6; }
            else { this.tint(a.colour, col).lerp(slate, .5); this.tint(b.colour, col2).lerp(slate, .3); }
            if (hot || hovered) {
                const c = chosenEdges.has(x.key) ? (light ? OUT_L : OUT) : inside ? (light ? INTERNAL_L : INTERNAL) : (out || (hovered && x.from === hover)) ? (light ? OUT_L : OUT) : (light ? IN_L : IN);
                col.copy(c).multiplyScalar(light ? 1 : .55); col2.copy(c);
                alpha = hot ? .95 : .75; width = Math.max(width + .6, hot ? 2.4 : 1.9);
            } else if (focus) { alpha *= .16; }
            col.toArray(A, i * 3); col2.toArray(B, i * 3); W[i] = width; AL[i] = Math.min(1, alpha);
            const arrow = hot || hovered || historical || (e <= 180 && x.relevant && !focus);
            if (arrow) this.arrowEdges.add(i); else this.arrowEdges.delete(i);
        };
        const attrs = ['iColorA', 'iColorB', 'iWidth', 'iAlpha'].map(name => this.edges!.attrs[name]);
        if (partial) {
            for (const i of affectedEdges) { edgeStyle(atlas.edges[i], i); for (const a of attrs) a.addUpdateRange(i * a.itemSize, a.itemSize); }
        } else { atlas.edges.forEach(edgeStyle); for (const a of attrs) a.clearUpdateRanges(); }
        if (!partial || affectedEdges.size) { for (const a of attrs) a.needsUpdate = true; this.updateArrows(); }
        this.invalidate();
    }
    private updateArrows() {
        if (!this.edges || !this.arrows) return;
        const src = this.edges.attrs, dst = this.arrows.attrs;
        let k = 0;
        for (const i of this.arrowEdges) {
            for (const name of ['iA', 'iB', 'iCurve', 'iCut', 'iMin', 'iCommunity']) {
                const a = src[name], b = dst[name]; (b.array as Float32Array).set((a.array as Float32Array).subarray(i * a.itemSize, (i + 1) * a.itemSize), k * b.itemSize);
            }
            (dst.iColor.array as Float32Array).set((src.iColorB.array as Float32Array).subarray(i * 3, i * 3 + 3), k * 3);
            const width = (src.iWidth.array as Float32Array)[i], alpha = (src.iAlpha.array as Float32Array)[i];
            (dst.iSize.array as Float32Array)[k] = 6.5 + Math.min(3, width * .5);
            (dst.iAlpha.array as Float32Array)[k] = Math.min(1, alpha * 1.15);
            k++;
        }
        this.arrows.geometry.instanceCount = k;
        for (const a of Object.values(dst)) a.needsUpdate = true;
    }
    setHighlight(h: Highlight) {
        const equal = (a: Set<string>, b: Set<string>) => a.size === b.size && [...a].every(k => b.has(k));
        if (equal(h.nodes, this.highlight.nodes) && equal(h.edges, this.highlight.edges)) return;
        this.highlight = h; this.restyle();
    }
    setHovered(key: string | null) { if (key !== this.hovered) { const previous = this.hovered; this.hovered = key; this.restyle(previous); } }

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
            this.screen[i * 4] = (cx * .5 + .5) * W; this.screen[i * 4 + 1] = (.5 - cy * .5) * H;
            this.screen[i * 4 + 2] = coreRadiusPx(n.size, ppu, n.kind === 'community', n.halo && !n.ghost, this.shortSide);
            this.screen[i * 4 + 3] = cw > 0 && cx > -1.2 && cx < 1.2 && cy > -1.2 && cy < 1.2 ? ppu : 0;
        }
    }
    private label(key: string) {
        let el = this.labels.get(key);
        if (!el) { el = this.host.ownerDocument.createElement('div'); el.className = 'gd-label'; el.hidden = true; el.appendChild(this.host.ownerDocument.createElement('span')); el.appendChild(this.host.ownerDocument.createElement('small')); this.labelLayer.appendChild(el); this.labels.set(key, el); }
        return el;
    }
    private drawLabels() {
        const atlas = this.atlas;
        if (!atlas) { this.labels.forEach(l => l.hidden = true); this.labelLeaders.setAttribute('d',''); return; }
        const sel = this.highlight.nodes, focus = sel.size > 0 || this.highlight.edges.size > 0;
        type L = Omit<Candidate,'w'|'h'> & {text:string;count:string;cls:string;colour:string};
        const out:L[] = [], hard:Rect[] = [];
        const add = (l:L) => { if(Number.isFinite(l.x) && Number.isFinite(l.y) && Number.isFinite(l.radius)) out.push(l); };
        for (const [i,g] of atlas.groups.entries()) {
            if(!this.regionLabels.has(g.key)) continue;
            const c=this.groupPos.subarray(i*4,i*4+4), s=this.toScreen(c[0],c[1],c[2],false);
            if(!s) continue;
            const radius=(c[3]+9)*s.ppu;
            if(radius>Math.min(this.width,this.height)*.65 || radius<18) continue;
            add({key:g.key,x:s.x,y:s.y,radius,text:compactName(g.label),count:String(g.members.length),cls:'gd-label-group',priority:42,colour:g.colour,region:true});
        }
        atlas.nodes.forEach((n,i)=>{
            const ppu=this.screen[i*4+3],x=this.screen[i*4],y=this.screen[i*4+1],r=this.screen[i*4+2];
            if(!ppu) return;
            const selected=sel.has(n.key), hovered=n.key===this.hovered, near=this.related.has(n.key);
            const obstacle=r*(selected||hovered?1.8:1)+3;
            hard.push({x:x-obstacle,y:y-obstacle,w:obstacle*2,h:obstacle*2});
            let priority=-1;
            if(hovered) priority=100;
            else if(selected) priority=80;
            else if(n.kind==='community') priority=60+Math.min(9,n.members.length/20);
            else if(near) priority=45;
            else if(!focus && !n.halo && ppu*6>13) priority=20+Math.min(9,n.size);
            else if(!focus && n.halo && ppu*6>60) priority=10;
            if(priority<0 || (!n.relevant && !selected && !hovered)) return;
            const community=n.kind==='community';
            add({key:n.key,x,y,radius:obstacle,text:community?compactName(n.label):n.label,count:community?String(n.members.length):'',
                cls:(community?'gd-label-community':'gd-label-file')+(hovered?' is-hovered':selected?' is-selected':near?' is-related':''),
                priority,colour:n.colour,region:false});
        });
        // Floating UI is also occupied screen space. Use actual rectangles,
        // not the toolbar's full (mostly empty) flex container.
        const bounds=this.host.getBoundingClientRect();
        for(const el of this.host.querySelectorAll<HTMLElement>(':scope > .gd-toolbar > .gd-tool-group, :scope > .gd-modebar, :scope > .gd-pin, :scope > .gd-legend-panel, :scope > .gd-dashboard')) {
            if(el.hidden || !el.getClientRects().length) continue;
            const r=el.getBoundingClientRect();
            if(r.width && r.height) hard.push({x:r.left-bounds.left-4,y:r.top-bounds.top-4,w:r.width+8,h:r.height+8});
        }
        out.sort((a,b)=>b.priority-a.priority || Number(this.labelPlacements.has(b.key))-Number(this.labelPlacements.has(a.key)) || a.key.localeCompare(b.key));
        // Bound measurement work before placement on very large exports.
        const candidates=out.slice(0,Math.min(360,Math.max(32,Math.ceil(this.width*this.height/1800))));
        if(this.labelMeasures.size>4096) this.labelMeasures.clear();
        const prepared=new Map<string,{l:L;el:HTMLDivElement;signature:string}>();
        const misses=new Map<string,HTMLDivElement>();
        // First write text and styles, then read actual DOM bounds in one batch.
        for(const l of candidates) {
            const el=this.label(l.key), cls='gd-label '+l.cls, signature=JSON.stringify([cls,l.text,l.count]);
            if(el.className!==cls) el.className=cls;
            if(el.firstChild!.textContent!==l.text) el.firstChild!.textContent=l.text;
            if(el.lastChild!.textContent!==l.count) el.lastChild!.textContent=l.count;
            if(el.style.getPropertyValue('--gd-tint')!==l.colour) el.style.setProperty('--gd-tint',l.colour);
            if(!this.labelMeasures.has(signature) && !misses.has(signature)) { el.hidden=false; el.classList.add('gd-label-measure'); misses.set(signature,el); }
            prepared.set(l.key,{l,el,signature});
        }
        for(const [signature,el] of misses) { const w=el.offsetWidth,h=el.offsetHeight; if(w>0 && h>0) this.labelMeasures.set(signature,{w,h}); }
        for(const el of misses.values()) el.classList.remove('gd-label-measure');
        const measured=[...prepared.values()].flatMap(({l,signature})=>{ const size=this.labelMeasures.get(signature); return size?[{...l,...size}]:[]; });
        const edges=measured.length?this.labelEdges():[];
        const placements=placeLabels(measured,hard,edges,this.width,this.height,this.labelPlacements);
        this.labelPlacements=placements;
        const lines:string[]=[];
        for(const [key,el] of this.labels) {
            const p=placements.get(key);
            if(!prepared.has(key)) { el.remove(); this.labels.delete(key); continue; }
            if(!p) { el.hidden=true; continue; }
            el.hidden=false;
            const transform=`translate(${p.x}px,${p.y}px)`;
            if(el.style.transform!==transform) el.style.transform=transform;
            if(p.leader) { const {x,y,X,Y}=p.leader; lines.push(`M${x.toFixed(1)} ${y.toFixed(1)}L${X.toFixed(1)} ${Y.toFixed(1)}`); }
        }
        const d=lines.join(' ');
        if(this.labelLeaders.getAttribute('d')!==d) this.labelLeaders.setAttribute('d',d);
    }
    /** Sample the displayed Bezier paths in camera space. Six segments are
     * sufficient for annotation obstruction estimates (not semantic evidence). */
    private labelEdges():Segment[] {
        const atlas=this.atlas!;
        const camera=this.navigation.camera, view=camera.matrixWorldInverse, projection=camera.projectionMatrix;
        const A=new THREE.Vector3(), B=new THREE.Vector3(), C=new THREE.Vector3(), P=new THREE.Vector3();
        const perspective=camera instanceof THREE.PerspectiveCamera, H=this.height,W=this.width;
        const ppu=(v:THREE.Vector3)=>projection.elements[5]*.5*H/(perspective?-v.z:1);
        const result:Segment[]=[];
        for(const e of atlas.edges) {
            const a=this.nodeIndex.get(e.from)!,b=this.nodeIndex.get(e.to)!;
            A.fromArray(this.pos,a*3).applyMatrix4(view); B.fromArray(this.pos,b*3).applyMatrix4(view);
            const pa=ppu(A),pb=ppu(B);
            if(pa<=0 || pb<=0) continue;
            const dx=B.x-A.x,dy=B.y-A.y,dz=B.z-A.z,len=Math.hypot(dx,dy,dz),xy=Math.hypot(dx,dy);
            C.copy(A).add(B).multiplyScalar(.5);
            C.x+=xy>1e-5?-dy/xy*len*.13:0; C.y+=xy>1e-5?dx/xy*len*.13:len*.13;
            const trim=(i:number,p:number,extra:number)=>{const n=atlas.nodes[i];return Math.min(.45,(coreRadiusPx(n.size,p,n.kind==='community',n.halo&&!n.ghost,this.shortSide)*1.2+extra)/p/Math.max(len,1e-3));};
            const t0=trim(a,pa,2),t1=1-trim(b,pb,3);
            let x=0,y=0;
            for(let j=0;j<=6;j++) {
                const t=t0+(t1-t0)*j/6,u=1-t;
                P.copy(A).multiplyScalar(u*u).addScaledVector(C,2*u*t).addScaledVector(B,t*t).applyMatrix4(projection);
                const X=(P.x*.5+.5)*W,Y=(.5-P.y*.5)*H;
                if(j && [x,y,X,Y].every(Number.isFinite) && Math.max(x,X)>=0 && Math.min(x,X)<=W && Math.max(y,Y)>=0 && Math.min(y,Y)<=H) result.push({x,y,X,Y});
                x=X;y=Y;
            }
        }
        return result;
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
            // Pick the entire rendered core, preferring the closest relative
            // centre when cores overlap rather than giving large nodes priority.
            const radius = this.screen[i * 4 + 2], distance = Math.hypot(this.screen[i * 4] - x, this.screen[i * 4 + 1] - y);
            if (distance > radius + 8) continue;
            const s = distance / Math.max(radius, 4) + (atlas.nodes[i].relevant ? 0 : .25);
            if (s < score) { score = s; best = i; }
        }
        return best >= 0 ? atlas.nodes[best] : null;
    }
    private pickEdge(x: number, y: number): VisibleEdge | null {
        const atlas = this.atlas;
        if (!atlas) return null;
        const cam = this.navigation.camera, view = cam.matrixWorldInverse, proj = cam.projectionMatrix;
        const A = new THREE.Vector3(), B = new THREE.Vector3(), C = new THREE.Vector3(), P = new THREE.Vector3(), Q = new THREE.Vector3();
        const project = (v: THREE.Vector3) => Q.copy(v).applyMatrix4(proj);
        const screenX = (v: THREE.Vector3) => (v.x * .5 + .5) * this.width;
        const screenY = (v: THREE.Vector3) => (.5 - v.y * .5) * this.height;
        const pixels = (v: THREE.Vector3) => proj.elements[5] * .5 * this.height / (cam instanceof THREE.PerspectiveCamera ? -v.z : 1);
        let best: VisibleEdge | null = null, dist = 6;
        for (const e of atlas.edges) {
            const a = this.nodeIndex.get(e.from)!, b = this.nodeIndex.get(e.to)!;
            A.fromArray(this.pos, a * 3).applyMatrix4(view); B.fromArray(this.pos, b * 3).applyMatrix4(view);
            const pa = pixels(A), pb = pixels(B);
            if (pa <= 0 || pb <= 0) continue;
            const dx = B.x - A.x, dy = B.y - A.y, dz = B.z - A.z, len = Math.hypot(dx, dy, dz), xy = Math.hypot(dx, dy);
            const bend = len * .13;
            C.copy(A).add(B).multiplyScalar(.5);
            C.x += xy > 1e-5 ? -dy / xy * bend : 0; C.y += xy > 1e-5 ? dx / xy * bend : bend;
            const ax = screenX(project(A)), ay = screenY(Q), bx = screenX(project(B)), by = screenY(Q), cx = screenX(project(C)), cy = screenY(Q);
            // Projected positive-depth Bézier curves lie in the projected control hull.
            if (x < Math.min(ax, bx, cx) - dist || x > Math.max(ax, bx, cx) + dist || y < Math.min(ay, by, cy) - dist || y > Math.max(ay, by, cy) + dist) continue;
            const trim = (i: number, ppu: number, extra: number) => { const n = atlas.nodes[i]; return Math.min(.45, (coreRadiusPx(n.size, ppu, n.kind === 'community', n.halo && !n.ghost, this.shortSide) * 1.2 + extra) / ppu / Math.max(len, 1e-3)); };
            const t0 = trim(a, pa, 2), t1 = 1 - trim(b, pb, 3);
            const point = (t: number) => { const u = 1 - t; project(P.copy(A).multiplyScalar(u * u).addScaledVector(C, 2 * u * t).addScaledVector(B, t * t)); };
            point(t0); let prevX = screenX(Q), prevY = screenY(Q);
            for (let j = 1; j <= 18; j++) {
                point(t0 + (t1 - t0) * j / 18);
                const qx = screenX(Q), qy = screenY(Q), sx = qx - prevX, sy = qy - prevY;
                const k = Math.max(0, Math.min(1, ((x - prevX) * sx + (y - prevY) * sy) / Math.max(1e-6, sx * sx + sy * sy)));
                const dd = Math.hypot(x - prevX - k * sx, y - prevY - k * sy);
                if (dd < dist) { dist = dd; best = e; }
                prevX = qx; prevY = qy;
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
    private clearHover() {
        this.hoverAt = null;
        if (this.hoverTimer) { window.clearTimeout(this.hoverTimer); this.hoverTimer = 0; }
        this.setHovered(null); this.hooks.hover(null, 0, 0);
    }
    private pointerDown = (e: PointerEvent) => {
        if (e.button !== 0) return;
        this.clearHover();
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
        const [x, y] = this.hoverAt, p = this.pick(x, y);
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
    private pointerLeave = () => this.clearHover();
    private doubleClick = (e: MouseEvent) => { const [x, y] = this.local(e); this.hooks.dblclick(this.pick(x, y, false)); };
    private key = (e: KeyboardEvent) => {
        if (e.altKey || e.ctrlKey || e.metaKey) return;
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
        else { const onlyHalo = atlas.nodes.every(m => m.halo); atlas.nodes.forEach((n, i) => { if (!n.halo || onlyHalo) add(i); }); }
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
    /** Fit the incident edges around the selected file, not around their centroid.
     * Target positions are the settled coordinates of the current cut, including
     * newly disclosed neighbours. Curves bow within the radial endpoint bound;
     * navigation reserves additional screen space for node cores and labels. */
    neighbourhoodBounds(keys: Iterable<string>): { centre: Vec; radius: number } | null {
        const atlas = this.atlas;
        if (!atlas) return null;
        const key = [...keys][0], i = key === undefined ? undefined : this.nodeIndex.get(key);
        if (i === undefined) return null;
        if (this.dirty) this.computeTargets();
        const centre = new THREE.Vector3().fromArray(this.target, i * 3);
        let radius = Math.max(14, atlas.nodes[i].size);
        const point = new THREE.Vector3();
        for (const index of this.adjacency.get(key) ?? []) {
            const e = atlas.edges[index], j = this.nodeIndex.get(e.from === key ? e.to : e.from)!;
            point.fromArray(this.target, j * 3);
            radius = Math.max(radius, centre.distanceTo(point) + atlas.nodes[j].size);
        }
        return { centre: centre.toArray() as Vec, radius };
    }
    fit(animate = true) { this.resize(); const b = this.bounds(); if (b) this.navigation.focus(b.centre, b.radius, animate); this.invalidate(); }
    focus(b: { centre: Vec; radius: number } | null, animate = true) { this.resize(); if (b) this.navigation.focus(b.centre, Math.max(b.radius, 14), animate); this.invalidate(); }
    /** Project the same visible membership and core scale as the atlas, even
     * for children that are not yet represented in the current cut. */
    communityScreens(side: Side, groups: { key: string; parent: string | null; members: string[] }[]): CommunityScreen[] {
        const source = this.sources[side];
        if (!source) return [];
        const { index, xyz } = source;
        return groups.map(g => {
            let x = 0, y = 0, z = 0;
            for (const id of g.members) { const i = index.get(id)! * 3; x += xyz[i]; y += xyz[i + 1]; z += xyz[i + 2]; }
            x /= g.members.length; y /= g.members.length; z /= g.members.length;
            let radius = 0;
            for (const id of g.members) { const i = index.get(id)! * 3; radius = Math.max(radius, Math.hypot(xyz[i] - x, xyz[i + 1] - y, xyz[i + 2] - z)); }
            const p = this.toScreen(x, y, z, false);
            if (!p) return { key: g.key, parent: g.parent, core: 0, extent: 0, onScreen: false };
            const size = communitySize(g.members.length), core = size * p.ppu, extent = radius * p.ppu;
            const visibleRadius = Math.max(extent, coreRadiusPx(size, p.ppu, true, false, this.shortSide));
            return { key: g.key, parent: g.parent, core, extent, onScreen: p.x + visibleRadius > 0 && p.x - visibleRadius < this.width && p.y + visibleRadius > 0 && p.y - visibleRadius < this.height };
        });
    }
    diagnostics() { const i = this.renderer.info; return { 'Draw calls (last frame)': i.render.calls, Triangles: i.render.triangles, 'GPU geometries': i.memory.geometries, 'GPU textures': i.memory.textures, 'Visible nodes': this.atlas?.nodes.length ?? 0, 'Visible connections': this.atlas?.edges.length ?? 0, 'Device pixel ratio': this.renderer.getPixelRatio(), 'Canvas (CSS px)': `${this.width} × ${this.height}`, 'Render loop active': this.frames.pending ? 'yes' : 'no (idle)', WebGL: this.renderer.capabilities.isWebGL2 ? '2' : '1' }; }
    private contextLost = (e: Event) => { e.preventDefault(); this.lost = true; this.frames.cancel(); this.hooks.failure('The graphics context was lost. The map will return when the GPU recovers, or reload the Observatory.'); };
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
        this.frames.cancel();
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
