import { ItemView, WorkspaceLeaf, TFile, Notice } from 'obsidian';
import { ArtifactStore, Observation, Comparison, Side, Reader, pairKey, invariant } from './artifacts';
import { Atlas, Mode, CutState, buildCut, buildDelta, groupKey, palette, NEUTRAL, Vec, isExpanded, languageColour, languageName, roleVisible } from './atlas';
import { LayoutJob, layoutInput } from './layout';
import { Physics, Positions } from './physics';
import { Scene, Pick, Settings } from './scene';
import type { CameraState } from './navigation';
import { semanticCut, sameCut } from './semantic-zoom';
import { Dashboard, Host, Pin, Target } from './dashboard';
import { Sidebar, targetKey } from './sidebar';
import { Investigation, handoff, comparisonHandoff } from './handoff';
import * as M from './metrics';
import { el, button, toggle, check, menu, fmt, plural } from './ui';
export const VIEW = 'gordian-observatory';
type Snapshot = { mode: Mode; state: CutState; pin: Pin | null; camera: CameraState; returnCamera: CameraState | null; target: Target | null };
type Prefs = { light: boolean | null; glow: boolean; reduced: boolean | null; lowQuality: boolean; stars: boolean; size: 'uniform' | 'lines'; semantic: boolean; legend: boolean; sidebar: boolean };
const PREFS = 'gordian-observatory-preferences';
const DEFAULT_PREFS: Prefs = { light: null, glow: true, reduced: null, lowQuality: false, stars: true, size: 'uniform', semantic: true, legend: true, sidebar: true };
const copyState = (s: CutState): CutState => ({ ...s, manual: new Map(s.manual), auto: new Set(s.auto), roles: new Set(s.roles), languages: s.languages ? new Set(s.languages) : undefined, scope: s.scope ? new Set(s.scope) : null });
const allRoles = (obs: Partial<Record<Side, Observation>>) => [...new Set(Object.values(obs).flatMap(o => o.facts.files.flatMap(f => Object.keys(f.roles))))].sort();
const allLanguages = (obs: Partial<Record<Side, Observation>>) => [...new Set(Object.values(obs).flatMap(o => o.facts.files.map(f => f.language)))].sort();
const dependencyIdentity = (side: Side, pair: { source: string; target: string }) => side + ':' + pairKey(pair.source, pair.target);
const targetIdentity = (t: Target | null) => t?.kind === 'edge' ? 'edge:' + t.pairs.map(p => dependencyIdentity(p.side, p.pair)).sort().join(',') : JSON.stringify(t);
const sameTarget = (a: Target | null, b: Target | null) => targetIdentity(a) === targetIdentity(b);

/** Owns one open view and one loaded export generation. It never executes Gordian. */
export class ObservatoryView extends ItemView implements Host {
    obs: Partial<Record<Side, Observation>> = {};
    comparisons: Comparison[] = [];
    store: ArtifactStore | null = null;
    mode: Mode = 'after';
    pin: Pin | null = null;
    private root!: HTMLElement;
    private stage!: HTMLElement;
    private sidebar!: Sidebar;
    private dashboard!: Dashboard;
    private toolbar!: HTMLElement;
    private modeBar!: HTMLElement;
    private pinChip!: HTMLElement;
    private legend!: HTMLElement;
    private card!: HTMLElement;
    private loading!: HTMLElement;
    private levelLabel!: HTMLElement;
    private scene: Scene | null = null;
    private physics: Partial<Record<Side, Physics>> = {};
    private atlas: Atlas | null = null;
    private owner = new Map<string, string>(); // side+file → representative key
    private colours: Partial<Record<Side, Map<string, { colour: string }>>> = {};
    private chromeState: { mode: Mode; level: number; pin: Pin | null; boundaryOnly: boolean } | null = null;
    private legendKey = '';
    private paletteLevel: Partial<Record<Side, number>> = {};
    private hoverIdentity: string | null = null;
    private job = new LayoutJob();
    private epoch = 0;
    private closed = false;
    private target: Target | null = null;
    private state: CutState = { level: 0, manual: new Map(), auto: new Set(), roles: new Set(), includeInactive: true, scope: null, boundaryOnly: false, size: 'uniform', allFiles: false };
    private back: Snapshot[] = [];
    private forward: Snapshot[] = [];
    private returnCamera: CameraState | null = null;
    private prefs: Prefs = { ...DEFAULT_PREFS };
    private media: MediaQueryList | null = null;
    private zoomCandidates: { key: string; parent: string | null; members: string[] }[] = [];
    private drag: { side: Side; files: number[]; start: Vec[] } | null = null;
    constructor(leaf: WorkspaceLeaf) { super(leaf); }
    getViewType() { return VIEW; }
    getDisplayText() { return 'Gordian Observatory'; }
    getIcon() { return 'orbit'; }
    get boundaryOnly() { return this.state.boundaryOnly; }

    async onOpen() {
        this.closed = false;
        try { Object.assign(this.prefs, JSON.parse(window.localStorage.getItem(PREFS) ?? '{}')); } catch { /* defaults */ }
        this.root = this.contentEl;
        this.root.replaceChildren();
        this.root.classList.add('gd-root');
        this.media = this.root.ownerDocument.defaultView?.matchMedia('(prefers-reduced-motion: reduce)') ?? null;
        this.media?.addEventListener('change', this.applySettings);
        this.build();
        this.root.addEventListener('keydown', this.keys);
        await this.reload();
    }
    private savePrefs() { try { window.localStorage.setItem(PREFS, JSON.stringify(this.prefs)); } catch { /* storage unavailable */ } }
    private settings(): Settings {
        const light = this.prefs.light ?? this.root.ownerDocument.body.classList.contains('theme-light');
        return { light, glow: this.prefs.glow, reduced: this.prefs.reduced ?? this.media?.matches ?? false, quality: this.prefs.lowQuality ? 1 : 2, stars: this.prefs.stars };
    }
    private applySettings = () => { const s = this.settings(); this.root.classList.toggle('gd-light', s.light); this.root.classList.toggle('gd-reduced', s.reduced); this.root.classList.toggle('gd-no-sidebar', !this.prefs.sidebar); this.scene?.updateSettings(s); this.legendUpdate(); };

    // ── Layout of the view ─────────────────────────────────────────────────
    private build() {
        this.sidebar = new Sidebar(this.root, this);
        this.stage = el(this.root, 'main', 'gd-stage');
        this.loading = el(this.stage, 'div', 'gd-loading');
        this.toolbar = el(this.stage, 'div', 'gd-toolbar');
        this.toolbar.setAttribute('role', 'toolbar');
        this.toolbar.setAttribute('aria-label', 'Map controls');
        const t = this.toolbar, group = () => el(t, 'div', 'gd-tool-group');
        let g = group();
        button(g, { label: 'Toggle sidebar', icon: 'panel-left', text: null, action: () => { this.prefs.sidebar = !this.prefs.sidebar; this.savePrefs(); this.applySettings(); } });
        g = group();
        button(g, { label: 'Back (Alt+←)', icon: 'arrow-left', text: null, action: () => this.navigate(false) });
        button(g, { label: 'Forward (Alt+→)', icon: 'arrow-right', text: null, action: () => this.navigate(true) });
        g = group();
        button(g, { label: 'Fit whole workspace (Home)', icon: 'scan', text: 'Fit', action: () => this.scene?.fit() });
        const dims = el(g, 'div', 'gd-segmented');
        const flat = button(dims, { label: 'Flat map (2D)', text: '2D', action: () => this.setSpatial(false) }), orbit = button(dims, { label: 'Orbit (3D)', text: '3D', action: () => this.setSpatial(true) });
        flat.dataset.dim = '2d'; orbit.dataset.dim = '3d';
        g = group();
        g.classList.add('gd-level');
        button(g, { label: 'Broader communities', icon: 'minus', text: null, action: () => this.setLevel(this.state.level + 1) });
        this.levelLabel = el(g, 'span', 'gd-level-label');
        button(g, { label: 'Finer communities', icon: 'plus', text: null, action: () => this.setLevel(this.state.level - 1) });
        g = group();
        const vis = button(g, { label: 'Visibility', icon: 'eye', action: () => menu(vis, b => this.visibilityMenu(b)) });
        const look = button(g, { label: 'Appearance', icon: 'palette', text: null, action: () => menu(look, b => this.appearanceMenu(b)) });
        this.modeBar = el(this.stage, 'div', 'gd-modebar gd-segmented');
        this.modeBar.setAttribute('aria-label', 'Snapshot');
        for (const [m, label] of [['before', 'Baseline'], ['delta', 'Changes'], ['after', 'Current']] as const) { const b = button(this.modeBar, { label, action: () => this.setMode(m) }); b.dataset.mode = m; }
        this.pinChip = el(this.stage, 'div', 'gd-pin');
        this.legend = el(this.stage, 'div', 'gd-legend-panel');
        this.card = el(this.stage, 'div', 'gd-card');
        this.card.hidden = true;
        this.dashboard = new Dashboard(this.stage, this);
        this.applySettings();
    }
    private visibilityMenu(b: HTMLElement) {
        el(b, 'h4', undefined, 'File roles');
        for (const role of allRoles(this.obs)) check(b, M.roleName(role), this.state.roles.has(role), v => { this.save(); v ? this.state.roles.add(role) : this.state.roles.delete(role); this.render(); });
        if (allLanguages(this.obs).length > 1) {
            el(b, 'h4', undefined, 'Languages');
            for (const lang of allLanguages(this.obs)) check(b, languageName(lang), this.state.languages?.has(lang) ?? true, v => { this.save(); this.state.languages ??= new Set(allLanguages(this.obs)); v ? this.state.languages.add(lang) : this.state.languages.delete(lang); this.render(); });
        }
        if (Object.values(this.obs).some(o => Object.keys(o.facts.boundary_resolution ?? {}).length)) {
            el(b, 'h4', undefined, 'Integration boundaries');
            check(b, 'Only pairs with boundary evidence', !!this.state.integrationOnly, v => { this.save(); this.state.integrationOnly = v; this.render(); }, 'Display filter only; pair counts include all selected relationship records');
        }
        el(b, 'h4', undefined, 'Scope');
        check(b, 'Files outside the analysed build', this.state.includeInactive, v => { this.save(); this.state.includeInactive = v; this.render(); }, 'Captured but not compiled in any analysed target');
        check(b, 'Show every file', this.state.allFiles, v => { this.save(); this.state.allFiles = v; this.render(); }, 'Expand all communities');
        check(b, 'Expand communities as you zoom', this.prefs.semantic, v => { this.prefs.semantic = v; this.savePrefs(); if (!v && this.state.auto.size) { this.state.auto.clear(); this.render(); } else this.scene?.invalidateSemantic(); });
        el(b, 'p', 'gd-note', 'Hidden files do not imply absent dependencies.');
    }
    private appearanceMenu(b: HTMLElement) {
        const s = this.settings();
        el(b, 'h4', undefined, 'Theme');
        const seg = el(b, 'div', 'gd-segmented gd-wide');
        toggle(button(seg, { label: 'Midnight', icon: 'moon', action: () => { this.prefs.light = false; this.savePrefs(); this.applySettings(); seg.querySelectorAll('button').forEach((x, n) => toggle(x as HTMLElement, n === 0)); } }), !s.light);
        toggle(button(seg, { label: 'Porcelain', icon: 'sun', action: () => { this.prefs.light = true; this.savePrefs(); this.applySettings(); seg.querySelectorAll('button').forEach((x, n) => toggle(x as HTMLElement, n === 1)); } }), s.light);
        el(b, 'h4', undefined, 'File size');
        const size = el(b, 'div', 'gd-segmented gd-wide');
        for (const [v, label] of [['uniform', 'Uniform'], ['lines', 'Lines of code']] as const) toggle(button(size, { label, action: () => { this.prefs.size = v; this.state.size = v; this.savePrefs(); this.render(); size.querySelectorAll('button').forEach(x => toggle(x as HTMLElement, x.textContent === label)); } }), this.prefs.size === v);
        if (allLanguages(this.obs).length > 1 && this.mode !== 'delta') {
            el(b, 'h4', undefined, 'File colour');
            check(b, 'Colour files by language', this.state.colourBy === 'language', v => { this.save(); this.state.colourBy = v ? 'language' : 'community'; this.render(); });
        }
        el(b, 'h4', undefined, 'Display');
        check(b, 'Glow', this.prefs.glow, v => { this.prefs.glow = v; this.savePrefs(); this.applySettings(); });
        check(b, 'Star field', this.prefs.stars, v => { this.prefs.stars = v; this.savePrefs(); this.applySettings(); });
        check(b, 'Reduced motion', s.reduced, v => { this.prefs.reduced = v; this.savePrefs(); this.applySettings(); });
        check(b, 'Lower GPU quality', this.prefs.lowQuality, v => { this.prefs.lowQuality = v; this.savePrefs(); this.applySettings(); }, 'Render at standard pixel density');
        check(b, 'Legend', this.prefs.legend, v => { this.prefs.legend = v; this.savePrefs(); this.legendUpdate(); });
        el(b, 'h4', undefined, 'Help');
        const row = el(b, 'div', 'gd-row');
        button(row, { label: 'Troubleshooting', icon: 'activity', action: () => this.dashboard.open({ kind: 'diagnostics' }) });
        button(row, { label: 'Reload export', icon: 'refresh-cw', action: () => void this.reload() });
    }

    // ── Loading ────────────────────────────────────────────────────────────
    private reader(): Reader {
        const adapter = this.app.vault.adapter;
        return { read: async (path, max) => { const name = 'gordian/' + path; const info = await adapter.stat(name); invariant(info?.type === 'file' && info.size <= max, `Missing or oversized export member: ${name}`); const data = await adapter.readBinary(name); invariant(data.byteLength <= max, 'Export changed during read'); return data; } };
    }
    private showLoading(title: string, text: string) {
        this.loading.hidden = false; this.loading.replaceChildren();
        const orbit = el(this.loading, 'div', 'gd-orbit'); el(orbit, 'span'); el(orbit, 'span'); el(orbit, 'span');
        el(this.loading, 'h2', undefined, title);
        el(this.loading, 'p', undefined, text);
    }
    async reload() {
        const e = ++this.epoch;
        this.job.stop(); this.dashboard.clear(); this.store?.close();
        this.store = null; this.obs = {}; this.comparisons = []; this.physics = {}; this.atlas = null;
        this.scene?.dispose(); this.scene = null;
        this.chromeState = null; this.legendKey = ''; this.paletteLevel = {}; this.hoverIdentity = null;
        this.root.classList.add('gd-is-loading');
        this.showLoading('Opening the observatory', 'Checking the export and its captured observations…');
        let store: ArtifactStore | null = null;
        try {
            store = await ArtifactStore.open(this.reader());
            if (e !== this.epoch || this.closed) { store.close(); return; }
            this.store = store;
            const a = await store.observation('after'), b = await store.observation('before');
            invariant(a, 'Missing current observation');
            const comparisons: Comparison[] = [];
            if (b) for (let n = 0; n < store.comparisonCount; n++) comparisons.push(await store.comparison(n, b, a));
            if (e !== this.epoch || this.closed) return;
            this.obs = { after: a, ...b ? { before: b } : {} };
            this.comparisons = comparisons;
            this.showLoading('Charting the architecture', `Arranging ${plural(a.facts.files.length, 'file')} by their observed dependencies…`);
            let bp: Positions | undefined;
            if (b) { bp = await this.job.run(layoutInput(b.facts)); if (e !== this.epoch || this.closed) return; this.physics.before = new Physics(layoutInput(b.facts), bp); }
            const anchors: Positions = {};
            if (bp) for (const [i, j] of Object.entries(comparisons[0].file_correspondence)) anchors[j] = bp[i];
            const ap = await this.job.run(layoutInput(a.facts, anchors));
            if (e !== this.epoch || this.closed) return;
            this.physics.after = new Physics(layoutInput(a.facts), ap);
            this.mode = 'after'; this.pin = null; this.target = null; this.back = []; this.forward = []; this.returnCamera = null;
            this.state = { level: a.facts.level, manual: new Map(), auto: new Set(), roles: new Set(allRoles(this.obs)), languages: new Set(allLanguages(this.obs)), includeInactive: true, scope: null, boundaryOnly: false, size: this.prefs.size, allFiles: false };
            this.colours = { after: palette(a.facts, a.facts.level), ...b ? { before: palette(b.facts, b.facts.level) } : {} };
            this.scene = new Scene(this.stage, this.settings(), { frame: this.frameHook, click: this.clicked, dblclick: this.doubleClicked, hover: this.hovered, drag: this.dragged, camera: this.cameraMoved, semantic: this.semantic, failure: s => this.message(s) });
            this.stage.insertBefore(this.scene.canvas, this.stage.firstChild);
            this.loading.hidden = true;
            this.root.classList.remove('gd-is-loading');
            this.render();
            this.scene.fit(false);
            this.sidebar.show('overview');
        } catch (error) {
            if (e !== this.epoch || this.closed) { store?.close(); return; }
            this.store?.close(); this.store = null; this.obs = {}; this.comparisons = []; this.scene?.dispose(); this.scene = null;
            this.loading.hidden = false; this.loading.replaceChildren();
            el(this.loading, 'h2', undefined, 'The observatory could not open this export');
            el(this.loading, 'p', 'gd-error', String(error instanceof Error ? error.message : error));
            el(this.loading, 'p', undefined, 'Gordian’s Markdown notes and command line remain available. If the export is from an older Gordian or was modified, generate a fresh Observatory vault.');
            const row = el(this.loading, 'div', 'gd-row');
            button(row, { label: 'Try again', icon: 'refresh-cw', cls: 'gd-primary', action: () => void this.reload() });
            button(row, { label: 'Open Overview note', icon: 'notebook-text', action: () => void this.openNote('Overview.md') });
        }
    }

    // ── Rendering the display cut ──────────────────────────────────────────
    side(): Side { return this.mode === 'before' ? 'before' : 'after'; }
    level(side: Side) { const o = this.obs[side]; return o ? Math.min(this.state.level, o.facts.levels.length - 1) : 0; }
    private scopeFor(side: Side): Set<string> | null {
        const p = this.pin;
        if (!p) return null;
        if (p.comparisonIndex !== undefined) return new Set(this.comparisons[p.comparisonIndex].scope[side]);
        if (p.side === side) return new Set(p.members);
        const c = this.comparisons[0];
        if (!c) return null;
        const m = side === 'after' ? new Map(Object.entries(c.file_correspondence)) : new Map(Object.entries(c.file_correspondence).map(([a, b]) => [b, a]));
        return new Set(p.members.flatMap(i => m.has(i) ? [m.get(i)!] : []));
    }
    private exactSeam(side: Side): Set<string> | null {
        const p = this.pin;
        if (!p) return null;
        if (p.comparisonIndex !== undefined) { const c = this.comparisons[p.comparisonIndex]; if (c.scope.kind === 'seam') return new Set(c.dependencies.flatMap(r => r[side] ? [pairKey(...r[side]!)] : [])); }
        if (p.kind === 'seam' && p.side === side && p.pairKeys) return new Set(p.pairKeys);
        return null;
    }
    /** Use the same canonical directed pairs as the file dashboard. Filters
     * still govern which neighbours are representable in the display cut. */
    private selectionFiles(o: Observation): ReadonlySet<string> | undefined {
        const t = this.target;
        if (t?.kind !== 'file' || t.side !== o.side || this.mode === 'delta') return;
        const ids = new Set<string>([t.id]);
        for (const p of o.incoming.get(t.id) ?? []) if (!this.state.integrationOnly || p.boundaries?.length) ids.add(p.source);
        for (const p of o.outgoing.get(t.id) ?? []) if (!this.state.integrationOnly || p.boundaries?.length) ids.add(p.target);
        return ids;
    }
    private render() {
        const o = this.obs[this.side()], scene = this.scene;
        if (!o || !scene) return;
        const state = { ...this.state, scope: this.scopeFor(o.side), disclose: this.selectionFiles(o) };
        const level = this.level(o.side);
        const visible = new Set(o.facts.files.filter(f => roleVisible(f, state)).map(f => f.id));
        this.zoomCandidates = [];
        // Top-down order; all levels use exactly the atlas's visible members.
        for (let l = level; l >= 0; l--) for (const g of o.facts.levels[l]) {
            const members = g.members.filter(i => visible.has(i));
            if (members.length < 2) continue;
            const parent = l < level ? o.owners[l + 1].get(members[0])! : null;
            this.zoomCandidates.push({ key: groupKey(l, g.id), parent: parent ? groupKey(l + 1, parent.id) : null, members });
        }
        if (this.paletteLevel[o.side] !== level) { this.colours[o.side] = palette(o.facts, level); this.paletteLevel[o.side] = level; }
        const atlas = this.mode === 'delta' ? buildDelta(this.obs.before!.facts, this.obs.after!.facts, this.comparisons[0], state, this.scopeFor('before'), this.scopeFor('after')) : buildCut(o.facts, state, o.side, o.owners);
        const seams = { before: this.exactSeam('before'), after: this.exactSeam('after') };
        if (seams.before || seams.after) for (const edge of atlas.edges) edge.relevant = edge.pairs.some(p => seams[p.side]?.has(pairKey(p.pair.source, p.pair.target)) ?? (this.pin?.side !== p.side && edge.relevant));
        this.atlas = atlas;
        this.hoverIdentity = null; this.card.hidden = true;
        this.owner.clear();
        for (const n of atlas.nodes) for (const m of n.members) this.owner.set(n.side + m, n.key);
        const sources: Partial<Record<Side, { index: Map<string, number>; xyz: Float32Array }>> = {};
        for (const s of ['before', 'after'] as const) if (this.physics[s]) sources[s] = this.physics[s]!;
        scene.setAtlas(atlas, sources, this.keysFor(this.target));
        this.applyHighlight();
        const previous = this.chromeState;
        if (!previous || previous.mode !== this.mode || previous.level !== this.state.level || previous.pin !== this.pin || previous.boundaryOnly !== this.state.boundaryOnly) {
            this.chromeState = { mode: this.mode, level: this.state.level, pin: this.pin, boundaryOnly: this.state.boundaryOnly };
            this.chrome();
        }
    }
    private chrome() {
        const o = this.obs[this.side()]!, levels = o.facts.levels.length, level = this.level(o.side);
        const groups = o.facts.levels[level]?.filter(g => g.members.length > 1).length ?? 0;
        this.levelLabel.textContent = this.mode === 'delta' ? 'Files' : `${plural(groups, 'community', 'communities')}`;
        this.levelLabel.title = `Partition level ${level + 1} of ${levels}`;
        this.levelLabel.parentElement!.querySelectorAll('button').forEach((b, n) => (b as HTMLButtonElement).disabled = this.mode === 'delta' || (n === 0 ? level >= levels - 1 : level <= 0));
        
        this.modeBar.hidden = !this.obs.before;
        this.modeBar.querySelectorAll<HTMLElement>('[data-mode]').forEach(b => toggle(b, b.dataset.mode === this.mode));
        this.pinChip.replaceChildren();
        this.pinChip.hidden = !this.pin;
        if (this.pin) {
            el(this.pinChip, 'span', 'gd-pin-kicker', 'Pinned');
            el(this.pinChip, 'strong', undefined, this.pin.label);
            el(this.pinChip, 'span', 'gd-faint', plural(this.scopeFor(o.side)?.size ?? 0, 'file'));
            toggle(button(this.pinChip, { label: 'Show only dependencies crossing the boundary', text: 'Boundary only', cls: 'gd-small', action: () => this.setBoundaryOnly(!this.state.boundaryOnly) }), this.state.boundaryOnly);
            button(this.pinChip, { label: 'Clear pinned scope', icon: 'x', text: null, cls: 'gd-quiet gd-small', action: () => this.clearPin() });
        }
        this.sidebar.refresh();
    }
    private legendUpdate() {
        const l = this.legend;
        if (!l) return;
        const key = JSON.stringify([this.prefs.legend, !!this.atlas, this.mode, this.state.size, this.state.colourBy, !!this.target]);
        if (key === this.legendKey) return;
        this.legendKey = key;
        l.replaceChildren();
        l.hidden = !this.prefs.legend || !this.atlas;
        this.scene?.invalidate();
        if (l.hidden) return;
        const row = (swatch: string, text: string) => { const r = el(l, 'div', 'gd-legend-row'); el(r, 'span', 'gd-swatch ' + swatch); el(r, 'span', undefined, text); };
        if (this.mode === 'delta') {
            row('is-add', 'Added'); row('is-remove', 'Removed'); row('is-changed', 'Modified / evidence changed'); row('is-dashed', 'No longer observed (not confirmed removed)'); row('is-ghost', 'Baseline-only file');
        } else {
            if (this.state.colourBy === 'language') {
                row('is-colour', 'Clusters — community');
                for (const lang of allLanguages(this.obs)) { const r = el(l, 'div', 'gd-legend-row'); const swatch = el(r, 'span', 'gd-swatch is-colour'); swatch.style.background = languageColour(lang); el(r, 'span', undefined, languageName(lang)); }
            } else row('is-colour', 'Colour — community');
            row('is-size', this.state.size === 'lines' ? 'File size — lines of code · cluster size — files' : 'Cluster size — number of files');
            row('is-taper', 'Lines widen toward the file depended on');
            if (Object.values(this.obs).some(o => Object.keys(o.facts.boundary_resolution ?? {}).length)) row('is-integration', 'Integration boundary (static contract)');
        }
        if (this.target) { row('is-out', 'Depends on (selected)'); row('is-in', 'Depended on by (selected)'); }
        button(l, { label: 'Hide legend', icon: 'x', text: null, cls: 'gd-quiet gd-legend-close', action: () => { this.prefs.legend = false; this.savePrefs(); this.legendUpdate(); } });
    }

    // ── Colours exposed to dashboards and sidebar ─────────────────────────
    communityColour(side: Side, id: string | null | undefined) { return (id && this.colours[side]?.get(id)?.colour) || NEUTRAL; }
    fileColour(side: Side, id: string) {
        const o = this.obs[side], f = o?.files.get(id);
        if (!o || !f) return NEUTRAL;
        if (this.mode !== 'delta' && this.state.colourBy === 'language') return languageColour(f.language);
        if (f.isolated) return NEUTRAL;
        const g = o.owners[this.level(side)]?.get(id);
        return this.communityColour(side, g?.id);
    }

    // ── Selection ──────────────────────────────────────────────────────────
    private keysFor(t: Target | null): { nodes: Set<string>; edges: Set<string> } {
        const nodes = new Set<string>(), atlas = this.atlas;
        if (!t || !atlas) return { nodes, edges: new Set() };
        const files = (side: Side, ids: Iterable<string>) => { for (const i of ids) { const mapped = this.mode === 'delta' && side === 'before' ? this.comparisons[0]?.file_correspondence[i] : undefined; const k = mapped ? this.owner.get('after' + mapped) ?? this.owner.get('before' + i) : this.owner.get(side + i); if (k) nodes.add(k); } };
        switch (t.kind) {
            case 'file': files(t.side, [t.id]); break;
            case 'community': { const key = groupKey(t.level, t.id); if (atlas.nodes.some(n => n.key === key && n.side === t.side)) nodes.add(key); else { const g = this.obs[t.side]?.facts.levels[t.level]?.find(c => c.id === t.id); if (g) files(t.side, g.members); } break; }
            case 'scope': { const s = this.obs[t.side]?.facts.scopes.find(x => x.key === t.key); if (s) files(t.side, s.members); break; }
            case 'pair': {
                const identity = dependencyIdentity(t.side, { source: t.source, target: t.target });
                const edges = new Set(atlas.edges.filter(e => e.pairs.some(p => dependencyIdentity(p.side, p.pair) === identity)).map(e => e.key));
                return { nodes, edges };
            }
            case 'edge': {
                const selected = new Set(t.pairs.map(p => dependencyIdentity(p.side, p.pair)));
                const edges = new Set(atlas.edges.filter(e => e.pairs.some(p => selected.has(dependencyIdentity(p.side, p.pair)))).map(e => e.key));
                return { nodes, edges };
            }
        }
        return { nodes, edges: new Set() };
    }
    private applyHighlight() { this.scene?.setHighlight(this.keysFor(this.target)); this.sidebar.select(targetKey(this.target)); this.legendUpdate(); this.scene?.invalidate(); }
    /** Select an object: highlight it in the map and open its dashboard. */
    selectTarget(t: Target) {
        const previous = this.target, changed = !sameTarget(t, previous);
        if (changed) this.save();
        if (t.kind === 'file' && !this.returnCamera && this.scene) this.returnCamera = this.scene.navigation.state();
        this.target = t;
        const revealed = this.reveal(t);
        this.dashboard.open(t);
        this.scene?.resize();
        if (revealed || (changed && (previous?.kind === 'file' || t.kind === 'file'))) this.render();
        else this.applyHighlight();
        if (t.kind === 'file') this.focus(t);
    }
    /** Makes a target representable in the current cut without moving the camera. */
    private reveal(t: Target) {
        let changed = false;
        if ((t.kind === 'file' || t.kind === 'community' || t.kind === 'scope' || t.kind === 'pair') && this.mode !== 'delta' && t.side !== this.side()) {
            this.mode = t.side; this.state.manual.clear(); this.state.auto.clear(); changed = true;
        }
        if (t.kind === 'file' || t.kind === 'pair') for (const id of t.kind === 'file' ? [t.id] : [t.source, t.target]) {
            const o = this.obs[t.side], f = o?.files.get(id);
            if (f && !Object.keys(f.roles).some(r => this.state.roles.has(r))) { Object.keys(f.roles).forEach(r => this.state.roles.add(r)); changed = true; }
            if (f && this.state.languages && !this.state.languages.has(f.language)) { this.state.languages.add(f.language); changed = true; }
            if (f && f.status === 'inactive' && !this.state.includeInactive) { this.state.includeInactive = true; changed = true; }
            if (o && t.kind === 'pair' && this.mode !== 'delta') for (let l = 0; l <= this.level(t.side); l++) {
                const g = o.owners[l]?.get(id);
                if (g && g.members.length > 1) { const k = groupKey(l, g.id); if (this.state.manual.get(k) !== true) { this.state.manual.set(k, true); changed = true; } }
            }
        }
        return changed;
    }
    focus(t: Target) {
        const scene = this.scene;
        if (!scene) return;
        if (!this.returnCamera) this.returnCamera = scene.navigation.state();
        if (t.kind === 'file') {
            const b = scene.neighbourhoodBounds(this.keysFor(t).nodes);
            if (b) scene.focus(b);
            return;
        }
        let ids: string[] = [], side: Side = 'after';
        if (t.kind === 'community') { side = t.side; ids = this.obs[t.side]?.facts.levels[t.level]?.find(c => c.id === t.id)?.members ?? []; }
        else if (t.kind === 'scope') { side = t.side; ids = this.obs[t.side]?.facts.scopes.find(s => s.key === t.key)?.members ?? []; }
        else if (t.kind === 'pair') { side = t.side; ids = [t.source, t.target]; }
        if (this.mode === 'delta' && side === 'before') { const map = this.comparisons[0].file_correspondence; ids = ids.map(i => map[i] ?? i); side = ids.every(i => this.physics.after?.index.has(i)) ? 'after' : 'before'; }
        const b = ids.length ? scene.fileBounds(side, ids) : scene.bounds(this.keysFor(t).nodes);
        if (b) scene.focus({ centre: b.centre, radius: Math.max(b.radius, 18) });
    }
    dismissed() {
        this.save();
        const wasFile = this.target?.kind === 'file';
        this.target = null;
        this.scene?.resize();
        if (wasFile) this.render(); else this.applyHighlight();
        if (this.returnCamera && this.scene) { this.scene.navigation.restore(this.returnCamera); this.returnCamera = null; }
        this.scene?.canvas.focus({ preventScroll: true });
    }
    private clicked = (p: Pick | null, e: PointerEvent) => {
        if (!p) { if (this.dashboard.isOpen) this.dashboard.close(); else if (this.target) { this.target = null; this.applyHighlight(); } return; }
        const t = this.pickTarget(p);
        if (!t) return;
        this.selectTarget(t);
        if (e.altKey && t.kind !== 'file') this.focus(t);
    };
    private doubleClicked = (p: Pick | null) => {
        if (!p || p.kind !== 'node') return;
        const n = p.value;
        if (n.kind === 'community' && n.level !== null) { this.toggleExpand(n.side, n.level, n.id); }
        // File clicks already frame their neighbourhood; no second flight.
    };
    private pickTarget(p: Pick): Target | null {
        if (p.kind === 'edge') return { kind: 'edge', pairs: p.value.pairs, status: p.value.status };
        const n = p.value;
        if (n.kind === 'community' && n.level !== null) return { kind: 'community', side: n.side, id: n.id, level: n.level };
        return { kind: 'file', side: n.ghost ? 'before' : n.side, id: n.id };
    }
    private hovered = (p: Pick | null, x: number, y: number) => {
        const c = this.card;
        if (!p || this.drag) { c.hidden = true; this.hoverIdentity = null; return; }
        const identity = p.kind + ':' + p.value.key;
        if (this.hoverIdentity !== identity) {
        this.hoverIdentity = identity;
        c.replaceChildren();
        if (p.kind === 'edge') {
            const e = p.value;
            el(c, 'strong', undefined, plural(e.pairs.length, 'dependency', 'dependencies'));
            el(c, 'span', undefined, `${plural(e.evidence, 'relationship record')}${e.status !== 'observed' ? ' · ' + M.historyName(e.status) : ''}`);
        } else {
            const n = p.value, o = this.obs[n.side]!;
            el(c, 'strong', undefined, n.label);
            if (n.kind === 'community') {
                const measured = M.sourceLines(n.members.map(i => o.files.get(i)));
                el(c, 'span', undefined, `${plural(n.members.length, 'file')} · ${fmt(measured.lines)} lines${measured.unavailable ? ' (incomplete source)' : ''}`);
                el(c, 'small', undefined, 'Click for details · double-click to expand');
            } else {
                const f = o.files.get(n.id)!;
                el(c, 'span', 'gd-faint', M.directory(f));
                el(c, 'span', undefined, `Depends on ${o.outgoing.get(n.id)?.length ?? 0} · depended on by ${o.incoming.get(n.id)?.length ?? 0}`);
                if (n.status && n.status !== 'unchanged') el(c, 'span', 'gd-tag', M.historyName(n.status));
                if (n.ghost) el(c, 'span', 'gd-tag', 'Baseline only');
            }
        }
        }
        c.hidden = false;
        const w = this.stage.clientWidth, h = this.stage.clientHeight;
        c.style.transform = `translate(${Math.min(x + 16, w - 300)}px, ${Math.min(y + 16, h - 110)}px)`;
    };

    // ── Physics and dragging ───────────────────────────────────────────────
    private frameHook = (_now: number) => {
        let moved = false;
        const sides: Side[] = this.mode === 'delta' ? ['before', 'after'] : [this.side()];
        for (const s of sides) if (this.physics[s]?.step()) moved = true;
        return moved;
    };
    private dragged = (phase: 'start' | 'move' | 'end', node: { side: Side; members: string[] }, delta: Vec) => {
        const ph = this.physics[node.side];
        if (!ph) return;
        if (phase === 'start') { const files = node.members.map(i => ph.index.get(i)!).filter(i => i !== undefined); this.drag = { side: node.side, files, start: files.map(f => ph.position(f)) }; this.card.hidden = true; return; }
        const d = this.drag;
        if (!d) return;
        if (phase === 'move') { const at = new Map(d.files.map((f, k) => [f, d.start[k]])); ph.hold(d.files, f => { const s = at.get(f)!; return [s[0] + delta[0], s[1] + delta[1], s[2] + delta[2]]; }); this.scene?.positionsChanged(); }
        else { ph.release(); this.drag = null; this.scene?.positionsChanged(); }
    };

    // ── Semantic zoom ──────────────────────────────────────────────────────
    private cameraMoved = () => { this.card.hidden = true; };
    /** Called by the scene after camera update, before drawing. No timer and
     * no cut rebuild unless a reachable expansion decision actually changes. */
    private semantic = () => {
        const scene = this.scene;
        if (!scene || !this.prefs.semantic || this.mode === 'delta' || this.state.allFiles || this.closed || this.drag) return;
        const screens = scene.communityScreens(this.side(), this.zoomCandidates);
        const next = semanticCut(screens, this.state.auto, this.state.manual,
                                 Math.min(scene.canvas.clientWidth, scene.canvas.clientHeight));
        if (!sameCut(next, this.state.auto)) { this.state.auto = next; this.render(); }
    };

    // ── State changes ──────────────────────────────────────────────────────
    expanded(side: Side, level: number, id: string) { const k = groupKey(level, id); return side === this.side() && isExpanded(this.state, k); }
    toggleExpand(side: Side, level: number, id: string) {
        this.save();
        const o = this.obs[side], k = groupKey(level, id);
        if (!o || this.mode === 'delta') return;
        if (side !== this.side()) { this.mode = side; this.state.manual.clear(); this.state.auto.clear(); }
        const g = o.facts.levels[level]?.find(c => c.id === id);
        if (!g) return;
        const open = !this.expanded(side, level, id);
        this.state.allFiles = false;
        this.state.manual.set(k, open);
        if (open) {
            // Explicit exploration exposes files, while neighbours stay aggregated.
            for (let l = 0; l <= this.level(side); l++) {
                for (const i of g.members) { const p = o.owners[l]?.get(i); if (p && p.members.length > 1) this.state.manual.set(groupKey(l, p.id), true); }
            }
        }
        this.render();
    }
    private setLevel(level: number) {
        const o = this.obs[this.side()];
        if (!o || level < 0 || level >= o.facts.levels.length || level === this.state.level) return;
        this.save();
        this.state.level = level; this.state.manual.clear(); this.state.auto.clear();
        if (this.target?.kind === 'community') { this.target = null; this.dashboard.clear(); }
        this.render();
    }
    setMode(mode: Mode) {
        if (mode === this.mode || (!this.obs.before && mode !== 'after')) return;
        this.save();
        this.mode = mode;
        this.state.manual.clear(); this.state.auto.clear();
        this.render();
        if (this.target) { const selected = this.keysFor(this.target); if (!selected.nodes.size && !selected.edges.size && this.target.kind !== 'history' && this.target.kind !== 'diagnostics') { this.target = null; this.dashboard.clear(); } this.applyHighlight(); }
    }
    private setSpatial(spatial: boolean) { const s = this.scene; if (!s || s.navigation.spatial === spatial) return; s.navigation.setSpatial(spatial); this.toolbar.querySelectorAll<HTMLElement>('[data-dim]').forEach(b => toggle(b, (b.dataset.dim === '3d') === spatial)); s.invalidate(); }
    pinScope(p: Pin) { this.save(); this.pin = p; this.state.boundaryOnly = p.kind === 'seam'; this.render(); this.sidebar.show('pinned'); }
    pinHistory(index: number) { const c = this.comparisons[index]; if (!c) return; this.pinScope({ label: c.scope.kind === 'workspace' ? 'Whole workspace comparison' : `Fixed ${c.scope.kind} comparison`, kind: 'historical', id: c.scope.id, side: 'before', members: c.scope.before, comparisonIndex: index, investigation: null }); this.setMode('delta'); }
    clearPin() { this.save(); this.pin = null; this.state.boundaryOnly = false; this.render(); }
    setBoundaryOnly(v: boolean) { if (v !== this.state.boundaryOnly) { this.save(); this.state.boundaryOnly = v; this.render(); } }
    addFile(side: Side, id: string) {
        const old = this.pin?.kind === 'files' && this.pin.side === side ? this.pin.members : [];
        const members = [...new Set([...old, id])].sort();
        if (members.length > 48) { this.message('A pinned file selection is limited to 48 files. Use an audit island for larger investigations.'); return; }
        const i: Investigation = { kind: members.length === 1 ? 'file' : 'files', members, label: `${members.length}-file investigation` };
        this.pinScope({ label: i.label, kind: 'files', id: null, side, members, investigation: i });
        new Notice(`Pinned ${plural(members.length, 'file')}`);
    }

    // ── History ────────────────────────────────────────────────────────────
    private snapshot(): Snapshot | null { return this.scene ? { mode: this.mode, state: copyState(this.state), pin: this.pin ? { ...this.pin, members: [...this.pin.members] } : null, camera: this.scene.navigation.state(), returnCamera: this.returnCamera, target: this.target } : null; }
    private save() { const h = this.snapshot(); if (h) { this.back.push(h); if (this.back.length > 100) this.back.shift(); this.forward = []; } }
    private navigate(forward: boolean) {
        const from = forward ? this.forward : this.back, to = forward ? this.back : this.forward, e = from.pop(), now = this.snapshot();
        if (!e || !now) return;
        to.push(now);
        this.mode = e.mode; this.state = copyState(e.state); this.pin = e.pin; this.target = e.target; this.returnCamera = e.returnCamera;
        if (e.target) this.dashboard.open(e.target); else this.dashboard.clear();
        this.scene?.resize();
        this.render();
        this.scene?.navigation.restore(e.camera);
        this.toolbar.querySelectorAll<HTMLElement>('[data-dim]').forEach(b => toggle(b, (b.dataset.dim === '3d') === e.camera.spatial));
        this.applyHighlight();
    }

    // ── Agent references and notes ─────────────────────────────────────────
    private async clipboard(text: string) {
        try { await this.root.ownerDocument.defaultView!.navigator.clipboard.writeText(text); new Notice('Agent investigation reference copied'); }
        catch (error) { this.message('Clipboard unavailable: ' + String(error)); }
    }
    copy(side: Side, i: Investigation) { const o = this.obs[side]; if (o && this.store) void this.clipboard(handoff(o.facts, side, this.store.generation, i, this.comparisons[0], o.descriptor.overview)); }
    copyHistory(n: number) { if (this.store && this.comparisons[n]) void this.clipboard(comparisonHandoff(this.comparisons[n], this.store.generation)); }
    copyPin() { const p = this.pin; if (!p) return; if (p.comparisonIndex !== undefined) this.copyHistory(p.comparisonIndex); else if (p.investigation) this.copy(p.side, p.investigation); }
    copyInvestigation() {
        if (this.pin) return this.copyPin();
        const t = this.target;
        if (t?.kind === 'file') return this.copy(t.side, { kind: 'file', id: t.id, members: [t.id], label: this.obs[t.side]?.files.get(t.id)?.path ?? t.id });
        if (t?.kind === 'community') { const g = this.obs[t.side]?.facts.levels[t.level]?.find(c => c.id === t.id); if (g) return this.copy(t.side, { kind: 'community', id: g.id, members: g.members, level: t.level, label: g.label }); }
        if (t?.kind === 'scope') { const s = this.obs[t.side]?.facts.scopes.find(x => x.key === t.key); if (s) return this.copy(t.side, { kind: s.kind, id: s.id, members: s.members, level: this.obs[t.side]!.facts.level, label: s.label }); }
        if (t?.kind === 'history') return this.copyHistory(t.index);
        this.message('Select a file, community, seam or island first.');
    }
    async openNote(path: string) { const f = this.app.vault.getAbstractFileByPath(path); if (f instanceof TFile) await this.app.workspace.getLeaf('tab').openFile(f); else this.message('Note unavailable: ' + path); }
    diagnostics() { return { ...(this.scene?.diagnostics() ?? {}), 'Layout settling': Object.values(this.physics).some(p => p?.awake) ? 'yes' : 'no (asleep)', 'Files in layout': this.physics.after?.ids.length ?? 0 }; }
    focusSearch() { if (!this.prefs.sidebar) { this.prefs.sidebar = true; this.applySettings(); } this.sidebar.focusSearch(); }
    fitView() { this.scene?.fit(); }
    private message(s: string) { new Notice(s, 8000); }
    private keys = (e: KeyboardEvent) => {
        const typing = (e.target as HTMLElement).matches?.('input, textarea');
        if (e.key === 'Escape' && !typing) { if (this.root.querySelector('.gd-menu')) return; if (this.dashboard.isOpen) this.dashboard.close(); else if (this.target) { this.target = null; this.applyHighlight(); } }
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'f') { e.preventDefault(); this.focusSearch(); }
        if (e.altKey && e.key === 'ArrowLeft') { e.preventDefault(); this.navigate(false); }
        if (e.altKey && e.key === 'ArrowRight') { e.preventDefault(); this.navigate(true); }
    };
    async onClose() {
        this.closed = true; this.epoch++;
        this.job.stop();
        this.dashboard?.clear(); this.store?.close(); this.store = null;
        this.scene?.dispose(); this.scene = null;
        this.chromeState = null; this.legendKey = ''; this.paletteLevel = {}; this.hoverIdentity = null;
        this.obs = {}; this.comparisons = []; this.physics = {}; this.atlas = null; this.pin = null; this.target = null; this.back = []; this.forward = [];
        this.media?.removeEventListener('change', this.applySettings);
        this.root?.removeEventListener('keydown', this.keys);
        this.root?.replaceChildren();
        this.root?.classList.remove('gd-root', 'gd-light', 'gd-reduced', 'gd-no-sidebar', 'gd-is-loading');
    }
}
