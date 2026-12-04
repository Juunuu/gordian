/** Object dashboards: a dismissible overlay that never replaces navigation. All
 * figures are exported Core facts or transparent counts over them (metrics.ts). */
import type { ArtifactStore, Comparison, EntityRow, EvidenceRow, FileFact, Observation, Pair, Scope, Side } from './artifacts';
import { invariant, pairKey } from './artifacts';
import type { Investigation } from './handoff';
import type { Mode } from './atlas';
import * as M from './metrics';
import * as C from './charts';
import { el, button, details, fmt, pct, bytes, plural } from './ui';
export type Pin = { label: string; kind: 'community' | 'seam' | 'island' | 'files' | 'historical'; id: string | null; side: Side; members: string[]; level?: number; pairKeys?: string[]; investigation: Investigation | null; comparisonIndex?: number };
export type Target =
    | { kind: 'file'; side: Side; id: string }
    | { kind: 'community'; side: Side; id: string; level: number }
    | { kind: 'scope'; side: Side; key: string }
    | { kind: 'edge'; pairs: { side: Side; pair: Pair }[]; status: string }
    | { kind: 'pair'; side: Side; source: string; target: string }
    | { kind: 'history'; index: number }
    | { kind: 'diagnostics' };
export interface Host {
    obs: Partial<Record<Side, Observation>>;
    comparisons: Comparison[];
    store: ArtifactStore | null;
    level(side: Side): number;
    communityColour(side: Side, id: string | null | undefined): string;
    fileColour(side: Side, id: string): string;
    selectTarget(t: Target): void;
    focus(t: Target): void;
    expanded(side: Side, level: number, id: string): boolean;
    toggleExpand(side: Side, level: number, id: string): void;
    pinScope(p: Pin): void;
    addFile(side: Side, id: string): void;
    copy(side: Side, i: Investigation): void;
    copyHistory(index: number): void;
    pinHistory(index: number): void;
    setMode(m: Mode): void;
    openNote(path: string): void;
    diagnostics(): Record<string, string | number>;
    dismissed(): void;
}
const KIND_TITLE: Record<string, string> = { file: 'File', community: 'Community', seam: 'Seam', island: 'Review island', edge: 'Dependencies', pair: 'Dependency', history: 'Snapshot comparison', diagnostics: 'Troubleshooting' };
const sideName = (s: Side) => s === 'before' ? 'Baseline snapshot' : 'Current snapshot';
type View = () => void;

export class Dashboard {
    readonly root: HTMLElement;
    private stack: View[] = [];
    private serial = 0;
    target: Target | null = null;
    constructor(parent: HTMLElement, private host: Host) {
        this.root = el(parent, 'section', 'gd-dashboard');
        this.root.setAttribute('role', 'dialog');
        this.root.setAttribute('aria-modal', 'false');
        this.root.hidden = true;
        this.root.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); this.close(); } });
    }
    get isOpen() { return !this.root.hidden; }
    open(t: Target) { this.target = t; this.stack = []; this.show(() => this.render(t)); }
    close() { if (this.root.hidden) return; this.serial++; this.root.hidden = true; this.root.replaceChildren(); this.target = null; this.stack = []; this.host.dismissed(); }
    clear() { this.serial++; this.root.hidden = true; this.root.replaceChildren(); this.target = null; this.stack = []; }
    private show(v: View, push = true) { if (push) this.stack.push(v); this.serial++; this.root.hidden = false; this.root.replaceChildren(); v(); this.root.scrollTop = 0; }
    private push(v: View) { this.show(v); }
    private back() { if (this.stack.length > 1) { this.stack.pop(); this.show(this.stack[this.stack.length - 1], false); } }
    private render(t: Target) {
        switch (t.kind) {
            case 'file': return this.file(t.side, t.id);
            case 'community': return this.community(t.side, t.id, t.level);
            case 'scope': return this.scope(t.side, t.key);
            case 'edge': return this.edge(t.pairs, t.status);
            case 'pair': { const o = this.host.obs[t.side], p = o?.pairs.get(pairKey(t.source, t.target)); if (o && p) this.pair(o, p); return; }
            case 'history': return this.history(t.index);
            case 'diagnostics': return this.diagnostics();
        }
    }
    // ── Frame ──────────────────────────────────────────────────────────────
    private frame(kind: string, title: string, subtitle: string | null, accent: string | null) {
        const head = el(this.root, 'header', 'gd-dash-head');
        if (accent) this.root.style.setProperty('--gd-accent', accent); else this.root.style.removeProperty('--gd-accent');
        const bar = el(head, 'div', 'gd-dash-bar');
        if (this.stack.length > 1) button(bar, { label: 'Back', icon: 'arrow-left', text: null, cls: 'gd-quiet', action: () => this.back() });
        el(bar, 'span', 'gd-kicker', kind);
        el(bar, 'span', 'gd-spacer');
        button(bar, { label: 'Close (Esc)', icon: 'x', text: null, cls: 'gd-quiet gd-close', action: () => this.close() }).focus({ preventScroll: true });
        const h = el(head, 'h2', 'gd-dash-title', title);
        h.title = title;
        if (subtitle) el(head, 'p', 'gd-dash-subtitle', subtitle);
        const actions = el(head, 'div', 'gd-dash-actions');
        const body = el(this.root, 'div', 'gd-dash-body');
        return { actions, body, head };
    }
    private section(parent: HTMLElement, title: string, note?: string) {
        const s = el(parent, 'section', 'gd-section');
        const h = el(s, 'div', 'gd-section-head');
        el(h, 'h3', undefined, title);
        if (note) el(h, 'p', 'gd-note', note);
        return s;
    }
    private async load<T>(parent: HTMLElement, fn: () => Promise<T>, render: (v: T) => void) {
        const token = this.serial, wait = el(parent, 'p', 'gd-loading-line', 'Loading…');
        try { const v = await fn(); if (token === this.serial) { wait.remove(); render(v); } }
        catch (e) { if (token === this.serial) { wait.textContent = String(e instanceof Error ? e.message : e); wait.className = 'gd-error'; } }
    }
    private fileLink(parent: HTMLElement, o: Observation, id: string, extra?: string) {
        const f = o.files.get(id), b = el(parent, 'button', 'gd-link');
        b.type = 'button';
        const d = el(b, 'span', 'gd-dot'); d.style.setProperty('--gd-dot', this.host.fileColour(o.side, id));
        el(b, 'span', 'gd-link-name', M.fileName(f, id.slice(0, 12)));
        if (f) el(b, 'span', 'gd-link-path', M.directory(f));
        if (extra) el(b, 'span', 'gd-link-extra', extra);
        b.title = f?.path ?? id;
        b.addEventListener('click', () => this.host.selectTarget({ kind: 'file', side: o.side, id }));
        return b;
    }
    private paged<T>(parent: HTMLElement, items: T[], size: number, row: (parent: HTMLElement, item: T) => void) {
        const area = el(parent, 'div', 'gd-list');
        const render = (page: number) => {
            area.replaceChildren();
            for (const it of items.slice(page * size, page * size + size)) row(area, it);
            if (items.length > size) {
                const nav = el(area, 'div', 'gd-pager');
                button(nav, { label: 'Previous page', icon: 'chevron-left', text: null, action: () => render(page - 1) }).disabled = page === 0;
                el(nav, 'span', undefined, `${page * size + 1}–${Math.min(items.length, page * size + size)} of ${items.length.toLocaleString()}`);
                button(nav, { label: 'Next page', icon: 'chevron-right', text: null, action: () => render(page + 1) }).disabled = (page + 1) * size >= items.length;
            }
        };
        render(0);
        return area;
    }
    private copyAction(actions: HTMLElement, side: Side, i: Investigation) { button(actions, { label: 'Copy agent reference', icon: 'bot', text: 'Agent reference', title: 'Copy a reproducible investigation reference for an agent using the Gordian skill', cls: 'gd-primary', action: () => this.host.copy(side, i) }); }
    private limitations(parent: HTMLElement, o: Observation) {
        const lim = o.facts.coverage.limitations;
        if (!lim.length) return;
        const box = details(parent, `Analysis limitations (${lim.length})`);
        const ul = el(box, 'ul', 'gd-bullets');
        for (const l of lim) el(ul, 'li', undefined, l);
    }

    // ── File ───────────────────────────────────────────────────────────────
    file(side: Side, id: string) {
        const o = this.host.obs[side], f = o?.files.get(id);
        if (!o || !f) return;
        const level = this.host.level(side), s = M.fileSummary(o, id, level);
        const inv: Investigation = { kind: 'file', members: [id], id, label: f.path };
        const { actions, body } = this.frame(KIND_TITLE.file + (side === 'before' ? ' · baseline' : ''), M.fileName(f), `${f.language} · ${f.path}`, this.host.fileColour(side, id));
        button(actions, { label: 'Focus in map', icon: 'locate-fixed', text: 'Focus', action: () => this.host.focus({ kind: 'file', side, id }) });
        if (f.source) button(actions, { label: 'View captured source', icon: 'file-code', text: 'Source', action: () => this.push(() => this.source(o, f)) });
        if (f.note) button(actions, { label: 'Open source note', icon: 'notebook-text', text: 'Note', action: () => this.host.openNote(f.note!) });
        button(actions, { label: 'Add to pinned investigation', icon: 'pin', text: 'Pin', action: () => this.host.addFile(side, id) });
        this.copyAction(actions, side, inv);
        C.hero(body, [
            { label: 'Lines of code', value: fmt(f.lines), hint: f.lines === null ? 'Source not captured' : 'Captured source lines' },
            { label: 'Depended on by', value: fmt(s.incoming.length), hint: 'Files with an observed dependency on this file', cls: 'is-in' },
            { label: 'Depends on', value: fmt(s.outgoing.length), hint: 'Files this file has an observed dependency on', cls: 'is-out' },
            { label: 'Relationship records', value: fmt(s.inEvidence + s.outEvidence), hint: 'Canonical relationship records supporting these dependencies (this dependency view)' },
            { label: 'Semantic entities', value: fmt(f.entities), hint: 'Definitions located in this file' },
        ]);
        const membership = el(body, 'div', 'gd-chips');
        if (s.community) { const c = el(membership, 'button', 'gd-chip'); c.type = 'button'; const d = el(c, 'span', 'gd-dot'); d.style.setProperty('--gd-dot', this.host.communityColour(side, s.community.id)); el(c, 'span', undefined, s.community.label); c.title = 'Open community'; c.addEventListener('click', () => this.host.selectTarget({ kind: 'community', side, id: s.community!.id, level })); }
        for (const r of Object.keys(f.roles)) el(membership, 'span', 'gd-chip is-plain', M.roleName(r));
        el(membership, 'span', 'gd-chip is-plain', M.statusName(f.status));
        const n = this.section(body, 'Neighbourhood', 'Arrows point from the dependent file to the file it depends on. Thickness shows relationship records. The map frames direct dependencies permitted by the current visibility filters.');
        const item = (l: M.Link) => ({ id: l.file, label: M.fileName(o.files.get(l.file)), count: l.pair.count, dot: this.host.fileColour(side, l.file) });
        C.ego(n, { label: M.fileName(f), dot: this.host.fileColour(side, id) }, s.ranked.filter(l => l.direction === 'in').map(item), s.ranked.filter(l => l.direction === 'out').map(item), other => this.host.selectTarget({ kind: 'file', side, id: other }));
        const bal = this.section(body, 'Dependency balance');
        C.stack(bal, [{ label: 'Depended on by (files)', value: s.incoming.length, cls: 'in' }, { label: 'Depends on (files)', value: s.outgoing.length, cls: 'out' }]);
        C.stack(bal, [{ label: 'Incoming records', value: s.inEvidence, cls: 'in' }, { label: 'Outgoing records', value: s.outEvidence, cls: 'out' }]);
        const by = this.section(body, 'Dependencies by community', 'Number of connected files in each community.');
        C.ranked(by, s.byCommunity.map(c => ({ label: c.label, value: c.inPairs + c.outPairs, dot: this.host.communityColour(side, c.id), split: [c.inPairs, c.outPairs] as [number, number], action: c.id ? () => this.host.selectTarget({ kind: 'community', side, id: c.id!, level }) : undefined })), { legend: ['Depended on by', 'Depends on'], empty: 'No dependencies observed in this dependency view.' });
        const ranked = this.section(body, 'Strongest connections', 'Ranked by relationship records. Select a row for the exact evidence.');
        this.paged(ranked, s.ranked, 10, (p, l) => {
            const row = el(p, 'div', 'gd-conn');
            el(row, 'span', 'gd-dir gd-' + l.direction, l.direction === 'in' ? '←' : '→').title = l.direction === 'in' ? 'Depends on this file' : 'This file depends on it';
            this.fileLink(row, o, l.file);
            const ev = button(row, { label: `Inspect ${l.pair.count} relationship records`, text: plural(l.pair.count, 'record'), cls: 'gd-quiet gd-small', action: () => this.push(() => this.pair(o, l.pair)) });
            ev.title = l.pair.kinds.map(M.kindName).join(', ');
        });
        if (!s.ranked.length) el(ranked, 'p', 'gd-empty', f.isolated ? 'No dependencies were observed for this file in this dependency view. Missing information is not proof of independence.' : 'None.');
        if (s.kinds.length) { const k = this.section(body, 'Relationship kinds', 'Number of dependencies whose evidence includes each kind.'); C.ranked(k, s.kinds.map(x => ({ label: M.kindName(x.kind), value: x.dependencies })), { unit: 'deps' }); }
        const ctx = this.section(body, 'Observation context');
        if (f.active_contexts.length) { const ul = el(ctx, 'ul', 'gd-bullets'); for (const c of f.active_contexts) el(ul, 'li', undefined, M.contextName(o.contexts.get(c))); }
        else el(ctx, 'p', 'gd-note', 'Not compiled in any captured build target. Shown for completeness; dependencies are only observed from analysed code.');
        const more = this.section(body, 'Explore evidence');
        const row = el(more, 'div', 'gd-row');
        button(row, { label: `Semantic entities (${f.entities})`, icon: 'shapes', action: () => this.push(() => this.list(o, f, 'entities')) }).disabled = !f.entities;
        button(row, { label: `All captured relationships touching this file (${f.relations})`, icon: 'list-tree', text: `All captured relationships (${f.relations})`, title: 'Includes relationships outside this dependency view', action: () => this.push(() => this.list(o, f, 'relationships')) }).disabled = !f.relations;
        const tech = details(body, 'Technical details');
        this.kv(tech, [['File reference', f.id], ['Content SHA-256', f.sha256 ?? 'not captured'], ['Captured size', bytes(f.bytes)], ['Status', f.status], ['Snapshot', sideName(side)]]);
        if (f.modules.length) { el(tech, 'h4', undefined, 'Module paths'); const ul = el(tech, 'ul', 'gd-bullets gd-mono'); for (const m of f.modules) el(ul, 'li', undefined, m.join('::')); }
    }
    private kv(parent: HTMLElement, rows: [string, string][]) { const dl = el(parent, 'dl', 'gd-kv'); for (const [k, v] of rows) { el(dl, 'dt', undefined, k); el(dl, 'dd', undefined, v); } return dl; }

    // ── Community ──────────────────────────────────────────────────────────
    community(side: Side, id: string, level: number) {
        const o = this.host.obs[side], g = o?.facts.levels[level]?.find(c => c.id === id);
        if (!o || !g) return;
        const s = M.communitySummary(o, g, level), colour = this.host.communityColour(side, id), m = g.metrics;
        const inv: Investigation = { kind: 'community', id, members: g.members, level, label: g.label };
        const expanded = this.host.expanded(side, level, id);
        const { actions, body } = this.frame(`${KIND_TITLE.community} · level ${level + 1} of ${o.facts.levels.length}`, g.label, `${plural(g.members.length, 'file')} · grouped by observed dependencies, not by ownership`, colour);
        button(actions, { label: 'Focus in map', icon: 'locate-fixed', text: 'Focus', action: () => this.host.focus({ kind: 'community', side, id, level }) });
        if (g.members.length > 1) button(actions, { label: expanded ? 'Collapse in map' : 'Expand in map', icon: expanded ? 'minimize-2' : 'maximize-2', text: expanded ? 'Collapse' : 'Expand', action: () => { this.host.toggleExpand(side, level, id); this.show(() => this.community(side, id, level), false); } });
        button(actions, { label: 'Pin as investigation scope', icon: 'pin', text: 'Pin', action: () => this.host.pinScope({ label: g.label, kind: 'community', id, side, members: g.members, level, investigation: inv }) });
        this.copyAction(actions, side, inv);
        C.hero(body, [
            { label: 'Files', value: fmt(g.members.length) },
            { label: 'Lines of code', value: fmt(m.source_lines ?? s.lines), hint: s.unavailableLines ? `${s.unavailableLines} files without captured source` : undefined },
            { label: 'Internal dependencies', value: fmt(m.internal_directed ?? s.internal) },
            { label: 'Incoming', value: fmt(m.incoming_directed ?? s.incoming), cls: 'is-in', hint: 'Dependencies from files outside this community' },
            { label: 'Outgoing', value: fmt(m.outgoing_directed ?? s.outgoing), cls: 'is-out', hint: 'Dependencies on files outside this community' },
        ]);
        const shape = this.section(body, 'Internal and boundary dependencies', 'Directed file-to-file dependencies.');
        C.stack(shape, [{ label: 'Internal', value: s.internal, cls: 'neutral' }, { label: 'Incoming', value: s.incoming, cls: 'in' }, { label: 'Outgoing', value: s.outgoing, cls: 'out' }]);
        const measures = this.section(body, 'Measurements');
        const grid = el(measures, 'div', 'gd-meters');
        C.meter(grid, 'Cohesion', m.cohesion ?? null, pct(m.cohesion), 'Share of all possible directed file-to-file dependencies inside the community that are observed.');
        C.meter(grid, 'Conductance', m.conductance ?? null, fmt(m.conductance, 2), 'Boundary connections ÷ the smaller of this community’s and the rest of the workspace’s connection volume. Lower means more self-contained.');
        if ('affinity_retention' in m) C.meter(grid, 'Affinity retention', m.affinity_retention, pct(m.affinity_retention), 'Share of incident weighted architectural affinity inside this inferred community. A discovery heuristic, not a dependency measurement.');
        C.meter(grid, 'Boundary concentration', m.boundary_concentration ?? null, pct(m.boundary_concentration), 'Share of boundary dependencies passing through the single busiest member file.');
        const near = this.section(body, 'Connected communities', 'Directed dependencies between this community and its neighbours at this level.');
        C.ranked(near, s.neighbours.map(n => ({ label: n.label, value: n.inPairs + n.outPairs, dot: this.host.communityColour(side, n.id), split: [n.inPairs, n.outPairs] as [number, number], action: n.id ? () => this.host.selectTarget({ kind: 'community', side, id: n.id!, level }) : undefined })), { legend: ['Incoming', 'Outgoing'], empty: 'No dependencies cross this community’s boundary.' });
        const comp = this.section(body, 'Composition');
        const two = el(comp, 'div', 'gd-columns');
        const pk = el(two, 'div'); el(pk, 'h4', undefined, 'Packages'); C.ranked(pk, s.packages.map(x => ({ label: x.label, value: x.value })), { unit: 'files', limit: 6 });
        const md = el(two, 'div'); el(md, 'h4', undefined, 'Modules'); C.ranked(md, s.modules.map(x => ({ label: x.label, value: x.value })), { unit: 'files', limit: 6 });
        if (s.roles.length > 1) { el(comp, 'h4', undefined, 'File roles'); C.stack(comp, s.roles.map((r, n) => ({ label: r.label, value: r.value, cls: 'seq' + Math.min(n, 4) }))); }
        const big = this.section(body, 'Largest files', 'By lines of code.');
        C.ranked(big, s.largest.map(f => ({ label: M.fileName(f), hint: f.path, value: f.lines, dot: this.host.fileColour(side, f.id), action: () => this.host.selectTarget({ kind: 'file', side, id: f.id }) })), { unit: 'lines', limit: 8 });
        const rec = el(body, 'div');
        void this.load(rec, () => o.record<Record<string, unknown>>('communities', g.key), r => {
            invariant(r && r.id === id, 'Missing community record');
            const deps = r.dependencies as Record<string, { relationship_composition: Record<string, number>; evidence_count: number }> | undefined;
            if (deps) {
                const kinds = this.section(rec, 'Relationship composition', 'Relationship records by kind and direction.');
                const all = M.composition(deps.internal?.relationship_composition, deps.incoming?.relationship_composition, deps.outgoing?.relationship_composition);
                C.ranked(kinds, all.map(k => ({ label: M.kindName(k.label), value: k.value, split: [deps.incoming?.relationship_composition[k.label] ?? 0, deps.outgoing?.relationship_composition[k.label] ?? 0] as [number, number] })), { legend: ['Incoming', 'Outgoing'], unit: 'records', limit: 8 });
                el(kinds, 'p', 'gd-note', `Internal records: ${fmt(deps.internal?.evidence_count ?? 0)} · incoming ${fmt(deps.incoming?.evidence_count ?? 0)} · outgoing ${fmt(deps.outgoing?.evidence_count ?? 0)}. Bars show boundary records only.`);
            }
            const boundary = Object.entries((r.boundary_participation as Record<string, number>) ?? {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
            if (boundary.length) { const b = this.section(rec, 'Boundary files', 'Members with the most dependencies crossing the boundary.'); C.ranked(b, boundary.map(([f, v]) => ({ label: M.fileName(o.files.get(f), f.slice(0, 10)), hint: o.files.get(f)?.path, value: v, dot: colour, action: () => this.host.selectTarget({ kind: 'file', side, id: f }) })), { unit: 'deps', limit: 8 }); }
            this.locality(rec, o, r.locality);
            this.cycles(rec, o, level, r.cycle_refs as string[] | undefined);
            const cov = r.coverage as Record<string, number> | undefined;
            if (cov && Object.keys(cov).length) {
                const c = this.section(rec, 'Coverage', 'References examined while extracting this community’s relationships.');
                this.kv(c, Object.entries(cov).sort(([a], [b]) => a.localeCompare(b)).map(([key, value]) => [key.replace(/_/g, ' '), fmt(value)]));
            }
            const tech = details(rec, 'Technical details');
            this.kv(tech, [['Community reference', id], ['Partition level', String(level)], ['Label basis', String(r.label_basis ?? '—')], ['Snapshot', sideName(side)]]);
        });
        if (level > 0) {
            const children = o.facts.levels[level - 1].filter(c => c.members.some(i => g.members.includes(i)));
            const sub = this.section(body, 'Sub-communities');
            C.ranked(sub, children.map(c => ({ label: c.label, value: c.members.length, dot: colour, action: () => this.host.selectTarget({ kind: 'community', side, id: c.id, level: level - 1 }) })), { unit: 'files', limit: 12 });
        }
        const mem = this.section(body, 'Member files');
        this.paged(mem, [...g.members].sort((a, b) => (o.files.get(a)?.path ?? a).localeCompare(o.files.get(b)?.path ?? b)), 12, (p, i) => this.fileLink(p, o, i, fmt(o.files.get(i)?.lines) + ' lines'));
    }

    private cycles(body: HTMLElement, o: Observation, level: number, refs?: string[]) {
        if (refs === undefined) return;
        const s = this.section(body, 'Architectural knots', 'Audit topology in this discovery projection. Quotient cycles are not evidence of file cycles.');
        if (!refs.length) { el(s, 'p', 'gd-note', 'No observed cyclic component involves this community.'); return; }
        this.paged(s, refs, 6, (p, id) => {
            const item = el(p, 'div');
            void this.load(item, () => o.record<{kind: string; communities: string[]; members?: string[]; file_edges?: [string,string][]; cross_community?: boolean}>('cycles', id), r => {
                invariant(r, 'Missing cycle record');
                const b = details(item, r.kind === 'file-scc' ? (r.cross_community ? 'Cross-community file SCC' : 'Internal file SCC') : 'Quotient SCC');
                this.paged(b, r.communities, 8, (parent, cid) => {
                    const g = o.facts.levels[level]?.find(c => c.id === cid);
                    if (g) button(parent, {label:'Open community',text:g.label,action:()=>this.host.selectTarget({kind:'community',side:o.side,id:cid,level})});
                });
                if (r.members) this.paged(b, r.members, 8, (parent, i) => this.fileLink(parent,o,i));
                if (r.file_edges) this.paged(b,r.file_edges,8,(parent,pair)=> {
                    button(parent,{label:'Inspect pair evidence',text:M.fileName(o.files.get(pair[0]))+' → '+M.fileName(o.files.get(pair[1])),
                        action:()=>this.host.selectTarget({kind:'pair',side:o.side,source:pair[0],target:pair[1]})});
                });
            });
        });
    }

    private locality(body: HTMLElement, o: Observation, raw: unknown) {
        if (!raw) return;
        type Target = { entity: string; label: string; kind: string; records: number; file_edges: [string, string][] };
        type Profile = { hop: number; files: number; source_lines: number; unavailable_source_files: number };
        const l = raw as {
            interior: string[]; incoming_boundary: string[]; outgoing_boundary: string[];
            boundary_files: number; permeability: number | null; incoming_permeability: number | null; outgoing_permeability: number | null;
            interface: Record<'incoming' | 'outgoing', { targets: Target[]; unknown_target_records: number }>;
            expansion: Record<'incoming' | 'outgoing' | 'combined', Profile[]>;
        };
        const s = this.section(body, 'Architectural locality', 'Observed static workspace relationships in this dependency view. Absence is not proof of independence.');
        this.kv(s, [['Interior files', fmt(l.interior.length)], ['Boundary files', fmt(l.boundary_files)],
            ['Boundary participation', pct(l.permeability)], ['Incoming participation', pct(l.incoming_permeability)],
            ['Outgoing participation', pct(l.outgoing_permeability)]]);
        for (const [label, ids] of [['Incoming boundary', l.incoming_boundary], ['Outgoing boundary', l.outgoing_boundary], ['Interior', l.interior]] as const) {
            const box = details(s, label + ' (' + ids.length + ')');
            this.paged(box, ids, 8, (p, i) => this.fileLink(p, o, i));
        }
        for (const d of ['incoming', 'outgoing'] as const) {
            const v = l.interface[d], box = details(s, (d === 'incoming' ? 'Externally consumed entities' : 'External dependency entities') + ' (' + v.targets.length + ')');
            el(box, 'p', 'gd-note', 'Context-specific observed targets, not declared public API. Records without target entity: ' + fmt(v.unknown_target_records));
            this.paged(box, v.targets, 8, (p, t) => {
                const item = details(p, t.label + ' · ' + fmt(t.records) + ' records');
                button(item, {label:'Inspect entity evidence (all captured contexts)',text:'Inspect entity',action:()=>{
                    void this.load(item,()=>o.record<EntityRow>('entities',t.entity),e=>{
                        invariant(e?.id===t.entity,'Missing entity record');
                        const sf=siteFile(e.source), f=sf?o.files.get(sf):undefined;
                        if(f) this.push(()=>this.entity(o,e,f));
                        else el(item,'p','gd-note','Entity has no captured workspace source; inspect its boundary pairs.');
                    });
                }});
                this.paged(item, t.file_edges, 8, (parent, pair) => {
                    if (o.pairs.has(pairKey(pair[0],pair[1]))) {
                        button(parent, { label: 'Inspect selected-view pair evidence', text: M.fileName(o.files.get(pair[0])) + ' → ' + M.fileName(o.files.get(pair[1])),
                            action: () => this.host.selectTarget({ kind: 'pair', side: o.side, source: pair[0], target: pair[1] }) });
                    } else {
                        this.fileLink(parent,o,pair[0],'broader measurement origin');
                        this.fileLink(parent,o,pair[1],'broader measurement target');
                    }
                });
            });
        }
        const reach = this.section(s, 'Context expansion', 'Cumulative reachable source, not required reading or a prediction of change impact.');
        for (const d of ['incoming', 'outgoing', 'combined'] as const) {
            const box = details(reach, d);
            this.kv(box, l.expansion[d].map(p => [String(p.hop) + ' hops',
                fmt(p.files) + ' files · ' + fmt(p.source_lines) + ' lines' + (p.unavailable_source_files ? ' · ' + p.unavailable_source_files + ' unavailable' : '')]));
        }
    }

    // ── Seams and islands ──────────────────────────────────────────────────
    scope(side: Side, key: string) {
        const o = this.host.obs[side], s = o?.facts.scopes.find(x => x.key === key);
        if (!o || !s) return;
        const level = o.facts.level;
        const inv: Investigation = { kind: s.kind, id: s.id, members: s.members, level, label: s.label };
        const { actions, body } = this.frame(KIND_TITLE[s.kind], s.label, s.kind === 'seam' ? 'An observed boundary between two communities. It is not necessarily the intended interface.' : 'A bounded set of files for review. Primary membership is not proof of isolation.', null);
        button(actions, { label: 'Focus in map', icon: 'locate-fixed', text: 'Focus', action: () => this.host.focus({ kind: 'scope', side, key }) });
        this.copyAction(actions, side, inv);
        const area = el(body, 'div');
        void this.load(area, () => o.record<Record<string, unknown>>('scopes', s.key), r => {
            invariant(r && r.id === s.id, 'Missing scope record');
            if (s.kind === 'seam') this.seam(area, actions, o, s, r, inv, level); else this.island(area, actions, o, s, r, inv);
        });
    }
    private seam(body: HTMLElement, actions: HTMLElement, o: Observation, s: Scope, r: Record<string, unknown>, inv: Investigation, level: number) {
        type Dir = { directed_count: number; evidence_count: number; file_edges: [string, string][]; relationship_composition: Record<string, number> };
        const ab = r.a_to_b as Dir, ba = r.b_to_a as Dir, [ca, cb] = r.communities as string[], sideA = r.side_a as string[], sideB = r.side_b as string[];
        const groups = o.facts.levels[level], ga = groups.find(g => g.id === ca), gb = groups.find(g => g.id === cb);
        const pairKeys = (r.file_edges as [string, string][]).map(p => pairKey(...p));
        button(actions, { label: 'Pin seam as investigation scope', icon: 'pin', text: 'Pin', action: () => this.host.pinScope({ label: s.label, kind: 'seam', id: s.id, side: o.side, members: s.members, level, pairKeys, investigation: inv }) });
        C.flow(body, { label: ga?.label ?? 'Side A', dot: this.host.communityColour(o.side, ca), files: sideA.length }, { label: gb?.label ?? 'Side B', dot: this.host.communityColour(o.side, cb), files: sideB.length }, { pairs: ab.directed_count, evidence: ab.evidence_count }, { pairs: ba.directed_count, evidence: ba.evidence_count });
        C.hero(body, [
            { label: 'A → B dependencies', value: fmt(ab.directed_count), cls: 'is-out' },
            { label: 'B → A dependencies', value: fmt(ba.directed_count), cls: 'is-in' },
            { label: 'Reciprocal file pairs', value: fmt((r.reciprocal_file_pairs as unknown[]).length), hint: 'File pairs with dependencies in both directions' },
            { label: 'Boundary concentration', value: pct(r.boundary_concentration as number | null), hint: 'Share of crossing dependencies through the busiest file' },
            { label: 'Lines of code', value: fmt(r.source_lines as number) },
        ]);
        const comp = this.section(body, 'Relationship composition', 'Relationship records by kind in each direction.');
        const kinds = M.composition(ab.relationship_composition, ba.relationship_composition);
        C.ranked(comp, kinds.map(k => ({ label: M.kindName(k.label), value: k.value, split: [ba.relationship_composition[k.label] ?? 0, ab.relationship_composition[k.label] ?? 0] as [number, number] })), { legend: ['B → A', 'A → B'], unit: 'records' });
        const part = r.boundary_participation as Record<string, number>;
        const files = this.section(body, 'Participating files', 'Crossing dependencies per file.');
        const cols = el(files, 'div', 'gd-columns');
        for (const [title, ids, g] of [['A · ' + (ga?.label ?? ''), sideA, ca], ['B · ' + (gb?.label ?? ''), sideB, cb]] as const) {
            const c = el(cols, 'div'); el(c, 'h4', undefined, title);
            C.ranked(c, [...ids].sort((x, y) => (part[y] ?? 0) - (part[x] ?? 0)).map(i => ({ label: M.fileName(o.files.get(i)), hint: o.files.get(i)?.path, value: part[i] ?? 0, dot: this.host.communityColour(o.side, g), action: () => this.host.selectTarget({ kind: 'file', side: o.side, id: i }) })), { limit: 8 });
        }
        const edges = this.section(body, 'Crossing dependencies', 'Select one to inspect its relationship records.');
        const list: { dir: 'A → B' | 'B → A'; pair: Pair }[] = [];
        for (const [dir, d] of [['A → B', ab], ['B → A', ba]] as const) for (const e of d.file_edges) { const p = o.pairs.get(pairKey(...e)); if (p) list.push({ dir, pair: p }); }
        this.paged(edges, list.sort((a, b) => b.pair.count - a.pair.count), 8, (p, x) => this.pairRow(p, o, x.pair, x.dir));
        const m = r.measurement as Record<string, unknown> | undefined;
        if (m) {
            const box = details(body, `Measured across ${M.lensPhrase(o.facts.audit_config?.measurement_lens)}`);
            el(box, 'p', 'gd-note', 'The seam was discovered in the current dependency view and re-measured in a broader one. These figures are separate from those above.');
            const ma = m.a_to_b as Dir, mb = m.b_to_a as Dir;
            this.kv(box, [['A → B dependencies', fmt(ma?.directed_count)], ['B → A dependencies', fmt(mb?.directed_count)], ['Relationship records', fmt(m.evidence_count as number)], ['Boundary concentration', pct(m.boundary_concentration as number | null)], ['Lines of code', fmt(m.source_lines as number)]]);
        }
        this.coverageDetails(body, r.coverage as Record<string, number> | undefined);
    }
    private island(body: HTMLElement, actions: HTMLElement, o: Observation, s: Scope, r: Record<string, unknown>, inv: Investigation) {
        const m = r.measurement as Record<string, unknown>, budget = (o.facts.audit_config?.budget as number | undefined) ?? null, lines = m.source_lines as number;
        button(actions, { label: 'Pin island as investigation scope', icon: 'pin', text: 'Pin', action: () => this.host.pinScope({ label: s.label, kind: 'island', id: s.id, side: o.side, members: s.members, level: o.facts.level, investigation: inv }) });
        const external = (m.external_files as string[]) ?? [];
        C.hero(body, [
            { label: 'Primary files', value: fmt(s.members.length) },
            { label: 'Lines of code', value: fmt(lines), hint: budget ? `Budget ${fmt(budget)} lines` : undefined },
            { label: 'Internal dependencies', value: fmt(m.internal_directed as number) },
            { label: 'Boundary dependencies', value: fmt((m.incoming_directed as number) + (m.outgoing_directed as number)), hint: 'Incoming plus outgoing' },
            { label: 'Related communities', value: fmt((r.communities as string[]).length) },
        ]);
        if (budget) { const b = this.section(body, 'Review budget'); C.meter(b, 'Source lines used', lines / budget, `${fmt(lines)} of ${fmt(budget)} (${pct(lines / budget)})`, r.budget_status === 'within' ? 'The island fits within the configured source-line budget.' : `Budget status: ${String(r.budget_status)}. Mandatory seeds are kept even when the budget cannot be met.`, Math.max(1, lines / budget)); }
        const shape = this.section(body, 'Internal and boundary dependencies', `Measured across ${M.lensPhrase(o.facts.audit_config?.measurement_lens)}.`);
        C.stack(shape, [{ label: 'Internal', value: m.internal_directed as number, cls: 'neutral' }, { label: 'Incoming', value: m.incoming_directed as number, cls: 'in' }, { label: 'Outgoing', value: m.outgoing_directed as number, cls: 'out' }]);
        const grid = el(shape, 'div', 'gd-meters');
        C.meter(grid, 'Cohesion', m.cohesion as number | null, pct(m.cohesion as number | null), 'Share of possible directed dependencies inside the island that are observed.');
        C.meter(grid, 'Conductance', m.conductance as number | null, fmt(m.conductance as number | null, 2), 'Boundary connections relative to the smaller connection volume. Lower is more self-contained.');
        if (r.discovery) el(body, 'p', 'gd-note', 'Locality below uses the audit measurement projection, which differs from the displayed discovery graph.');
        this.locality(body, o, m.locality);
        const comms = this.section(body, 'Related communities');
        const chips = el(comms, 'div', 'gd-chips');
        for (const c of r.communities as string[]) { const g = o.facts.levels[o.facts.level]?.find(x => x.id === c); const b = el(chips, 'button', 'gd-chip'); b.type = 'button'; const d = el(b, 'span', 'gd-dot'); d.style.setProperty('--gd-dot', this.host.communityColour(o.side, c)); el(b, 'span', undefined, g?.label ?? c.slice(0, 12)); if (g) b.addEventListener('click', () => this.host.selectTarget({ kind: 'community', side: o.side, id: c, level: o.facts.level })); }
        const prim = this.section(body, 'Primary review files', 'The files this island asks you to review.');
        this.paged(prim, s.members, 10, (p, i) => this.fileLink(p, o, i, fmt(o.files.get(i)?.lines) + ' lines'));
        const ctx = this.section(body, 'Surrounding context', 'Files outside the island connected to its members. Context only — not part of the review scope.');
        this.paged(ctx, external, 8, (p, i) => this.fileLink(p, o, i));
        if (!external.length) el(ctx, 'p', 'gd-empty', 'No connected files outside the island.');
        const origins = (r.origins as { origin: string; method: string; seeds: string[]; omitted_details?: { file: string; reason: string; source_lines: number }[] }[]) ?? [];
        const omitted = origins.flatMap(x => x.omitted_details ?? []);
        if (omitted.length) {
            const om = this.section(body, 'Omitted candidates', 'Files considered during discovery but left out, with the reason recorded by the audit.');
            this.paged(om, omitted, 8, (p, x) => { const row = el(p, 'div', 'gd-conn'); this.fileLink(row, o, x.file); el(row, 'span', 'gd-tag', `${x.reason.replace(/[-_]/g, ' ')} · ${fmt(x.source_lines)} lines`); });
        }
        const cyc = (r.cyclic_file_edges as unknown[]).length;
        const lim: string[] = [];
        if (cyc) lim.push(`${plural(cyc, 'dependency', 'dependencies')} inside the island participate in cycles.`);
        const unavailable = (m.unavailable_members as string[]) ?? [];
        if (unavailable.length) lim.push(`${plural(unavailable.length, 'member')} without captured source; line counts exclude them.`);
        if (lim.length) { const l = this.section(body, 'Things to know'); const ul = el(l, 'ul', 'gd-bullets'); for (const x of lim) el(ul, 'li', undefined, x); }
        const tech = details(body, 'Technical details');
        this.kv(tech, [['Island reference', s.id], ['Discovery method', origins.map(x => x.method).join(', ') || '—'], ['Budget status', String(r.budget_status)], ['Audit', o.facts.audit_id ?? '—']]);
    }
    private coverageDetails(parent: HTMLElement, cov: Record<string, number> | undefined) {
        if (!cov || !Object.keys(cov).length) return;
        const box = details(parent, 'Coverage');
        this.kv(box, Object.entries(cov).sort(([a], [b]) => a.localeCompare(b)).map(([key, value]) => [key.replace(/_/g, ' '), fmt(value)]));
    }

    // ── Dependencies and evidence ─────────────────────────────────────────
    private pairRow(parent: HTMLElement, o: Observation, p: Pair, tag?: string) {
        const row = el(parent, 'button', 'gd-pair-row'); row.type = 'button';
        if (tag) el(row, 'span', 'gd-tag', tag);
        el(row, 'span', 'gd-pair-name', `${M.fileName(o.files.get(p.source))} → ${M.fileName(o.files.get(p.target))}`);
        el(row, 'span', 'gd-pair-meta', plural(p.count, 'record'));
        row.title = `${o.files.get(p.source)?.path} → ${o.files.get(p.target)?.path}\n${p.kinds.map(M.kindName).join(', ')}`;
        row.addEventListener('click', () => this.host.selectTarget({ kind: 'pair', side: o.side, source: p.source, target: p.target }));
    }
    edge(pairs: { side: Side; pair: Pair }[], status: string) {
        if (pairs.length === 1) { const o = this.host.obs[pairs[0].side]; if (o) this.pair(o, pairs[0].pair); return; }
        const o0 = this.host.obs[pairs[0].side]!, total = pairs.reduce((n, p) => n + p.pair.count, 0);
        const { body } = this.frame(KIND_TITLE.edge, plural(pairs.length, 'dependency', 'dependencies'), status !== 'observed' ? `Change status: ${M.historyName(status)}` : 'Aggregated between the visible groups. Every directed file pair remains individually inspectable.', null);
        C.hero(body, [{ label: 'Directed file pairs', value: fmt(pairs.length) }, { label: 'Relationship records', value: fmt(total) }, { label: 'Source files', value: fmt(new Set(pairs.map(p => p.pair.source)).size) }, { label: 'Target files', value: fmt(new Set(pairs.map(p => p.pair.target)).size) }]);
        const kinds = M.composition(Object.fromEntries([...M.tally(pairs.flatMap(p => p.pair.kinds), k => k)]));
        const k = this.section(body, 'Relationship kinds', 'Number of dependencies whose evidence includes each kind.');
        C.ranked(k, kinds.map(x => ({ label: M.kindName(x.label), value: x.value })), { unit: 'deps', limit: 6 });
        const list = this.section(body, 'Dependencies', 'Ranked by relationship records.');
        this.paged(list, [...pairs].sort((a, b) => b.pair.count - a.pair.count), 10, (p, x) => this.pairRow(p, this.host.obs[x.side] ?? o0, x.pair, this.host.obs.before ? (x.side === 'before' ? 'Baseline' : 'Current') : undefined));
    }
    pair(o: Observation, p: Pair, page = 0) {
        const src = o.files.get(p.source)!, dst = o.files.get(p.target)!;
        const inv: Investigation = { kind: 'pair', members: [p.source], related: p.target, label: `${src.path} → ${dst.path}` };
        const { actions, body } = this.frame(KIND_TITLE.pair + (o.side === 'before' ? ' · baseline' : ''), `${M.fileName(src)} → ${M.fileName(dst)}`, `${M.fileName(src)} depends on ${M.fileName(dst)}`, this.host.fileColour(o.side, p.source));
        this.copyAction(actions, o.side, inv);
        const ends = el(body, 'div', 'gd-ends');
        this.fileLink(ends, o, p.source, 'depends on');
        el(ends, 'span', 'gd-ends-arrow', '↓');
        this.fileLink(ends, o, p.target);
        C.hero(body, [{ label: 'Relationship records', value: fmt(p.count) }, { label: 'Kinds', value: fmt(p.kinds.length), hint: p.kinds.map(M.kindName).join(', ') }, { label: 'Observation contexts', value: fmt(p.contexts.length) }]);
        const chips = el(body, 'div', 'gd-chips');
        for (const k of p.kinds) el(chips, 'span', 'gd-chip is-plain', M.kindName(k));
        if (p.boundaries?.length) el(body, 'p', 'gd-note', 'Integration boundary: '+p.boundaries.map(M.kindName).join(', ')+' · counts include all records in this pair.');
        const ctx = details(body, `Observation contexts (${p.contexts.length})`);
        const ul = el(ctx, 'ul', 'gd-bullets'); for (const c of p.contexts) el(ul, 'li', undefined, M.contextName(o.contexts.get(c)));
        const ev = this.section(body, 'Relationship records', 'Each record is one static observation in the captured source.');
        void this.load(ev, () => o.page<EvidenceRow>(`pair:${p.source}:${p.target}`, page, 'relationships'), rows => {
            invariant(rows.length === Math.min(o.store.pageSize, p.count - page * o.store.pageSize) && rows.every(r => r.from_file === p.source && r.to_file === p.target && p.kinds.includes(r.kind) && (r.context === null ? o.facts.projection.contexts === null : p.contexts.includes(r.context))), 'Dependency evidence does not match its dependency view');
            for (const r of rows) this.evidenceRow(ev, o, r);
            this.pager(ev, page, Math.ceil(p.count / o.store.pageSize), n => this.show(() => this.pair(o, p, n), false));
        });
    }
    private pager(parent: HTMLElement, page: number, pages: number | null, go: (n: number) => void, more = false) {
        if (page === 0 && (pages === null ? !more : pages <= 1)) return;
        const nav = el(parent, 'div', 'gd-pager');
        button(nav, { label: 'Previous page', icon: 'chevron-left', text: null, action: () => go(page - 1) }).disabled = page === 0;
        el(nav, 'span', undefined, `Page ${page + 1}${pages !== null ? ' of ' + pages : ''}`);
        button(nav, { label: 'Next page', icon: 'chevron-right', text: null, action: () => go(page + 1) }).disabled = pages === null ? !more : page + 1 >= pages;
    }
    private evidenceRow(parent: HTMLElement, o: Observation, r: EvidenceRow) {
        const b = el(parent, 'button', 'gd-evidence'); b.type = 'button';
        el(b, 'span', 'gd-tag', M.kindName(r.kind));
        el(b, 'span', 'gd-evidence-res', r.resolution);
        el(b, 'span', 'gd-mono gd-faint', r.id.slice(0, 12));
        b.addEventListener('click', () => this.push(() => this.evidence(o, r)));
    }
    evidence(o: Observation, r: EvidenceRow) {
        const f = o.files.get(r.from_file ?? '') ?? o.files.get(r.to_file ?? '');
        const { actions, body } = this.frame('Relationship record', M.kindName(r.kind), `Resolution: ${r.resolution}`, null);
        if (f) this.copyAction(actions, o.side, { kind: 'evidence', id: r.id, members: [f.id], evidence: r.id, label: `${r.kind} ${r.id.slice(0, 12)}` });
        if (r.from_file && r.to_file && o.files.has(r.from_file) && o.files.has(r.to_file)) { const ends = el(body, 'div', 'gd-ends'); this.fileLink(ends, o, r.from_file, 'from'); el(ends, 'span', 'gd-ends-arrow', '↓'); this.fileLink(ends, o, r.to_file, 'to'); }
        if (r.context) el(body, 'p', 'gd-note', 'Observation context: ' + M.contextName(o.contexts.get(r.context)));
        for (const [name, id] of [['Owner', r.owner], ['Target', r.target]] as const) {
            if (!id) continue;
            const s = this.section(body, name);
            void this.load(s, () => o.record<EntityRow>('entities', id), e => {
                invariant(e?.id === id, 'Missing entity record');
                const sf = siteFile(e.source), file = sf ? o.files.get(sf) : undefined;
                const b = el(s, 'button', 'gd-entity'); b.type = 'button';
                el(b, 'strong', undefined, e.qualified ?? e.name ?? '<unnamed>'); el(b, 'span', 'gd-tag', e.kind);
                if (file) { el(b, 'span', 'gd-faint', M.fileName(file)); b.addEventListener('click', () => this.push(() => this.entity(o, e, file))); } else b.disabled = true;
            });
        }
        const metadata = r.evidence?.metadata;
        if (typeof metadata?.boundary_resolver === 'string') {
            const section = this.section(body, 'Integration contract');
            this.kv(section, [['Mechanism', M.kindName(metadata.boundary_resolver)], ['Selector', typeof metadata.selector === 'string' ? metadata.selector : 'Not statically known'], ['Binding', typeof metadata.binding === 'string' ? metadata.binding : 'Not statically known']]);
            for (const [key, ref] of Object.entries(r.evidence?.references ?? {})) {
                if (key.startsWith('destination_context_') && ref.table === 'contexts') el(section, 'p', 'gd-note', 'Destination: '+M.contextName(o.contexts.get(ref.id)));
            }
        }
        const src = this.section(body, 'Source');
        const row = el(src, 'div', 'gd-row');
        for (const [name, site] of [['Occurrence', r.site], ['Target definition', r.target_site]] as const) { const sf = siteFile(site), file = sf ? o.files.get(sf) : undefined; if (file?.source) button(row, { label: `View ${name.toLowerCase()} source`, icon: 'file-code', text: name, action: () => this.push(() => this.source(o, file, site)) }); }
        for (const [name, site] of Object.entries(r.evidence?.locations ?? {})) {
            const sf = siteFile(site), file = sf ? o.files.get(sf) : undefined;
            if (file?.source) button(row, { label: 'View '+name.replace(/_/g,' '), icon: 'file-code', text: name.replace(/_/g,' '), action: () => this.push(() => this.source(o,file,site)) });
        }
        el(body, 'p', 'gd-note', 'Static observation. Derived locations and unresolved sites are not runtime traces.');
        const tech = details(body, 'Technical details');
        this.kv(tech, [['Record reference', r.id], ['Owner entity', r.owner ?? '—'], ['Target entity', r.target ?? '—']]);
        el(tech, 'pre', 'gd-pre', JSON.stringify(r, null, 2).slice(0, 24000));
    }
    entity(o: Observation, e: EntityRow, f: FileFact, page = 0) {
        const { actions, body } = this.frame('Semantic entity', e.qualified ?? e.name ?? '<unnamed>', `${e.kind} in ${M.fileName(f)}`, this.host.fileColour(o.side, f.id));
        this.copyAction(actions, o.side, { kind: 'symbol', id: e.id, members: [f.id], label: e.name ?? e.id });
        if (f.source) button(actions, { label: 'View definition source', icon: 'file-code', text: 'Source', action: () => this.push(() => this.source(o, f, e.source)) });
        this.fileLink(body, o, f.id);
        if (e.context) el(body, 'p', 'gd-note', 'Observation context: ' + M.contextName(o.contexts.get(e.context)));
        const ev = this.section(body, 'Captured relationships involving this entity');
        void this.load(ev, () => o.page<EvidenceRow>(`entity:${e.id}`, page, 'relationships'), rows => {
            for (const r of rows) { invariant(r.owner === e.id || r.target === e.id, 'Entity evidence index mismatch'); this.evidenceRow(ev, o, r); }
            if (!rows.length) el(ev, 'p', 'gd-empty', 'None captured.');
            this.pager(ev, page, null, n => this.show(() => this.entity(o, e, f, n), false), rows.length === o.store.pageSize);
        });
        const tech = details(body, 'Technical details');
        el(tech, 'pre', 'gd-pre', JSON.stringify(e, null, 2).slice(0, 24000));
    }
    private list(o: Observation, f: FileFact, table: 'entities' | 'relationships', page = 0) {
        const { body } = this.frame(table === 'entities' ? 'Semantic entities' : 'Captured relationships', M.fileName(f), table === 'entities' ? 'Definitions located in this file.' : 'Every captured relationship touching this file, including those outside the current dependency view.', this.host.fileColour(o.side, f.id));
        const area = el(body, 'div', 'gd-list');
        void this.load(area, () => o.page<EntityRow | EvidenceRow>(`${table === 'entities' ? 'symbols' : 'file'}:${f.id}`, page, table), rows => {
            if (!rows.length) el(area, 'p', 'gd-empty', 'No more records.');
            for (const r of rows) {
                if (table === 'entities') { const e = r as EntityRow, b = el(area, 'button', 'gd-entity'); b.type = 'button'; el(b, 'strong', undefined, e.qualified ?? e.name ?? '<unnamed>'); el(b, 'span', 'gd-tag', e.kind); b.addEventListener('click', () => this.push(() => this.entity(o, e, f))); }
                else this.evidenceRow(area, o, r as EvidenceRow);
            }
            const total = table === 'entities' ? f.entities : f.relations;
            this.pager(area, page, Math.ceil(total / o.store.pageSize), n => this.show(() => this.list(o, f, table, n), false));
        });
    }
    source(o: Observation, f: FileFact, site?: unknown) {
        const { actions, body } = this.frame('Captured source', M.fileName(f), f.path, this.host.fileColour(o.side, f.id));
        if (f.note) button(actions, { label: 'Open source note', icon: 'notebook-text', text: 'Note', action: () => this.host.openNote(f.note!) });
        el(body, 'p', 'gd-note', 'Source as captured in the snapshot — not your live checkout.');
        const lit = literal(site);
        void this.load(body, async () => { invariant(f.source && f.sha256 && o.store.memberHash(f.source) === f.sha256, 'Captured source unavailable'); return new Uint8Array(await o.store.bytes(f.source)); }, data => {
            let from = 0, end = Math.min(data.length, 60000), line = 1, mark: [number, number] | null = null;
            if (lit?.file === f.id) {
                const [a, b] = lit.bytes;
                invariant(a >= 0 && a <= b && b <= data.length, 'Invalid captured source range');
                from = a; let before = 0; while (from > 0 && before < 8) { from--; if (data[from] === 10) before++; } if (data[from] === 10) from++;
                end = b; let after = 0; while (end < data.length && after < 8) if (data[end++] === 10) after++;
                end = Math.min(end, from + 60000);
                for (let n = 0; n < from; n++) if (data[n] === 10) line++;
                mark = [a - from, b - from];
            } else if (site) el(body, 'p', 'gd-note', 'No exact source range was captured for this observation; showing the beginning of the file.');
            const text = new TextDecoder().decode(data.subarray(from, end)), pre = el(body, 'pre', 'gd-source');
            let offset = 0;
            const enc = new TextEncoder();
            for (const [n, s] of text.split('\n').entries()) {
                const row = el(pre, 'span', 'gd-src-line');
                const len = enc.encode(s).length;
                if (mark && offset + len >= mark[0] && offset <= mark[1]) row.classList.add('is-marked');
                offset += len + 1;
                el(row, 'span', 'gd-src-no', String(n + line));
                el(row, 'span', undefined, s || ' ');
            }
            (pre.querySelector('.is-marked') as HTMLElement | null)?.scrollIntoView({ block: 'center' });
            if (end < data.length) el(body, 'p', 'gd-note', 'Display is bounded; open the source note for the complete file.');
        });
    }

    // ── History ────────────────────────────────────────────────────────────
    history(index: number) {
        const c = this.host.comparisons[index], b = this.host.obs.before, a = this.host.obs.after;
        if (!c || !b || !a) return;
        const named = c.scope.id ? b.facts.scopes.find(s => s.id === c.scope.id)?.label ?? b.facts.levels.flat().find(g => g.id === c.scope.id)?.label : undefined;
        const scope = c.scope.kind === 'workspace' ? 'Whole workspace' : `Fixed ${c.scope.kind === 'file' ? 'file selection' : c.scope.kind}${named ? ' · ' + named : ''}`;
        const { actions, body } = this.frame(KIND_TITLE.history, scope, `Baseline ${b.facts.revision?.slice(0, 10) ?? b.facts.snapshot_fingerprint.slice(0, 10)} → current ${a.facts.revision?.slice(0, 10) ?? a.facts.snapshot_fingerprint.slice(0, 10)}`, null);
        button(actions, { label: 'Show changes in the map', icon: 'git-compare', text: 'Show changes', action: () => this.host.setMode('delta') });
        button(actions, { label: 'Pin compared scope', icon: 'pin', text: 'Pin', action: () => this.host.pinHistory(index) });
        button(actions, { label: 'Copy historical agent reference', icon: 'bot', text: 'Agent reference', cls: 'gd-primary', action: () => this.host.copyHistory(index) });
        if (c.compatibility.limitations.length || c.compatibility.coverage_warning) {
            const w = el(body, 'div', 'gd-callout');
            el(w, 'strong', undefined, c.compatibility.coverage_warning ? 'Analysis coverage differs between snapshots' : 'Comparison limitations');
            if (c.compatibility.coverage_warning) el(w, 'p', undefined, 'A dependency that is “no longer observed” may still exist; it is not confirmed as removed.');
            const ul = el(w, 'ul', 'gd-bullets'); for (const l of c.compatibility.limitations) el(ul, 'li', undefined, l);
        }
        const inv = M.tally(c.inventory, r => r.status), deps = M.tally(c.dependencies, r => r.status);
        C.hero(body, [
            { label: 'Files added', value: fmt(inv.get('added') ?? 0), cls: 'is-add' },
            { label: 'Files removed', value: fmt(inv.get('removed') ?? 0) },
            { label: 'Files modified', value: fmt(inv.get('modified') ?? 0) },
            { label: 'Dependencies added', value: fmt(deps.get('observed-addition') ?? 0), cls: 'is-add' },
            { label: 'No longer observed', value: fmt((deps.get('no-longer-observed') ?? 0) + (deps.get('observed-removal') ?? 0)), hint: `${deps.get('observed-removal') ?? 0} confirmed removals; the rest are qualified absences` },
        ]);
        const tabs = el(body, 'div', 'gd-tabs'), panel = el(body, 'div');
        const groups: [string, string][] = [['measurements', c.scope.kind === 'workspace' ? 'Workspace' : 'Selected scope'], ...(c.scope.kind !== 'workspace' ? [['workspace', 'Whole workspace'], ['outside_scope', 'Outside the scope']] as [string, string][] : [])];
        const show = (key: string) => {
            tabs.querySelectorAll('button').forEach(x => x.classList.toggle('is-active', x.dataset.key === key));
            panel.replaceChildren();
            const m = c[key] as { before: Record<string, number | null>; after: Record<string, number | null> } | undefined;
            if (!m) { el(panel, 'p', 'gd-empty', 'Not measured.'); return; }
            const row = (k: string, label: string, format?: (n: number | null) => string, definition?: string) => (k in m.before || k in m.after) ? [{ label, before: m.before[k] ?? null, after: m.after[k] ?? null, format, definition }] : [];
            C.paired(panel, [...row('files', 'Files'), ...row('source_lines', 'Lines of code'), ...row('internal_directed', 'Internal dependencies'), ...row('incoming_directed', 'Incoming dependencies'), ...row('outgoing_directed', 'Outgoing dependencies'), ...row('distinct_external_files', 'Connected outside files'), ...row('reciprocal_pairs', 'Reciprocal file pairs'), ...row('cohesion', 'Cohesion', pct, 'Share of possible internal directed dependencies observed'), ...row('conductance', 'Conductance', n => fmt(n, 3), 'Boundary connections relative to the smaller connection volume'), ...row('boundary_concentration', 'Boundary concentration', pct), ...row('boundary_files', 'Boundary files'), ...row('permeability', 'Boundary participation', pct), ...row('incoming_permeability', 'Incoming participation', pct), ...row('outgoing_permeability', 'Outgoing participation', pct), ...row('consumed_entities', 'Observed consumed entities'), ...row('dependency_entities', 'External dependency entities'), ...row('combined_2hop_lines', 'Two-hop reachable source lines'), ...row('combined_2hop_unavailable', 'Two-hop unavailable files')]);
        };
        for (const [k, label] of groups) { const t = el(tabs, 'button', 'gd-tab', label); t.type = 'button'; t.dataset.key = k; t.addEventListener('click', () => show(k)); }
        show(groups[0][0]);
        const files = this.section(body, 'File changes');
        C.stack(files, ['added', 'modified', 'relocation-candidate', 'removed', 'unchanged'].filter(k => inv.get(k)).map((k, n) => ({ label: M.historyName(k), value: inv.get(k)!, cls: k === 'added' ? 'add' : k === 'removed' ? 'remove' : k === 'unchanged' ? 'neutral' : 'seq' + n })));
        const changed = c.inventory.filter(r => r.status !== 'unchanged');
        this.paged(files, changed, 10, (p, r) => { const row = el(p, 'div', 'gd-conn'); el(row, 'span', 'gd-tag is-' + r.status, M.historyName(r.status)); if (r.after) this.fileLink(row, a, r.after); else if (r.before) this.fileLink(row, b, r.before); });
        const dp = this.section(body, 'Dependency changes', 'Each change keeps the exact directed pair from its own snapshot.');
        C.stack(dp, ['observed-addition', 'composition-changed', 'no-longer-observed', 'observed-removal', 'retained'].filter(k => deps.get(k)).map(k => ({ label: M.historyName(k), value: deps.get(k)!, cls: k === 'observed-addition' ? 'add' : k === 'retained' ? 'neutral' : k === 'composition-changed' ? 'seq1' : 'remove' })));
        const list = c.dependencies.filter(r => r.status !== 'retained');
        this.paged(dp, list, 8, (p, r) => {
            const box = el(p, 'div', 'gd-change');
            el(box, 'span', 'gd-tag is-' + r.status, M.historyName(r.status));
            for (const side of ['before', 'after'] as const) { const ref = r[side], o = this.host.obs[side]; if (ref && o) { const pr = o.pairs.get(pairKey(...ref)); if (pr) this.pairRow(box, o, pr, side === 'before' ? 'Baseline' : 'Current'); } }
            if (r.limitations?.length) el(box, 'p', 'gd-note', r.limitations.join('; '));
        });
        const ce = c.community_evolution as { overlaps?: { before: string; after: string; intersection: number; jaccard: number; split: boolean; merge: boolean }[]; status?: string; levels?: number[] } | null;
        if (ce?.overlaps?.length) {
            const s = this.section(body, 'Community membership', 'Overlap between baseline and current communities. Overlap is not identity: communities are rediscovered independently.');
            const lb = ce.levels?.[0] ?? b.facts.level, la = ce.levels?.[1] ?? a.facts.level;
            const name = (o: Observation, l: number, id: string) => o.facts.levels[l]?.find(g => g.id === id)?.label ?? id.slice(0, 10);
            const rows = ce.overlaps.filter(x => x.jaccard < 1 || x.split || x.merge).sort((x, y) => x.jaccard - y.jaccard);
            if (!rows.length) el(s, 'p', 'gd-empty', 'Every community kept exactly the same corresponding members.');
            this.paged(s, rows, 8, (p, x) => { const row = el(p, 'div', 'gd-overlap'); el(row, 'span', undefined, name(b, lb, x.before)); el(row, 'span', 'gd-faint', '→'); el(row, 'span', undefined, name(a, la, x.after)); el(row, 'span', 'gd-tag', `${x.intersection} shared · ${pct(x.jaccard)} overlap${x.split ? ' · split' : ''}${x.merge ? ' · merge' : ''}`); });
        }
        const evo = c.evolving_islands as { islands?: { members: string[]; intersection: number }[]; limitation?: string } | null;
        if (evo?.islands?.length) {
            const s = this.section(body, 'Rediscovered islands', evo.limitation ?? 'Independently rediscovered in the current snapshot; membership answers a different question than the fixed scope.');
            for (const isl of evo.islands) { el(s, 'p', 'gd-note', `${plural(isl.members.length, 'file')}, ${isl.intersection} shared with the fixed scope`); this.paged(s, isl.members, 8, (p, i) => this.fileLink(p, a, i)); }
        }
        if (this.host.comparisons.length > 1) { const other = this.section(body, 'Other comparisons'); const row = el(other, 'div', 'gd-row'); this.host.comparisons.forEach((x, n) => { if (n !== index) button(row, { label: x.scope.kind === 'workspace' ? 'Whole workspace' : `Fixed ${x.scope.kind}`, icon: 'git-compare', action: () => this.host.selectTarget({ kind: 'history', index: n }) }); }); }
        const tech = details(body, 'Technical details');
        this.kv(tech, [['Comparison', c.comparison_id], ['Baseline snapshot', c.before_snapshot], ['Current snapshot', c.after_snapshot], ['Comparability', c.compatibility.status], ['Analyses', c.analysis_ids.map(x => x ?? 'none').join(' / ')]]);
    }
    diagnostics() {
        const { body } = this.frame(KIND_TITLE.diagnostics, 'Renderer diagnostics', 'For troubleshooting display or performance problems.', null);
        this.kv(body, Object.entries(this.host.diagnostics()).map(([k, v]) => [k, String(v)]));
        el(body, 'p', 'gd-note', 'The map renders only while something moves. When idle the render loop stops entirely.');
    }
}
function siteFile(site: unknown): string | null { if (!site || typeof site !== 'object') return null; const s = site as Record<string, unknown>; return typeof s.file === 'string' ? s.file : typeof s.attributed_file === 'string' ? s.attributed_file : siteFile(s.origin); }
function literal(site: unknown): { file: string; bytes: [number, number] } | null {
    if (!site || typeof site !== 'object') return null;
    const s = site as Record<string, unknown>;
    if (typeof s.file === 'string' && Array.isArray(s.bytes) && s.bytes.length === 2 && s.bytes.every(n => typeof n === 'number' && Number.isSafeInteger(n))) return { file: s.file, bytes: s.bytes as [number, number] };
    return literal(s.mapping);
}
