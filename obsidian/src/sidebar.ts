/** Stable navigation surface. Selecting objects highlights rows; it never
 * replaces the section the user is browsing. */
import type { ArtifactStore, Comparison, Observation, Side } from './artifacts';
import { languageName, languageColour, type Mode } from './atlas';
import type { Pin, Target } from './dashboard';
import * as M from './metrics';
import * as C from './charts';
import { el, button, icon, details, fmt, plural, toggle, check } from './ui';
export interface SidebarHost {
    obs: Partial<Record<Side, Observation>>;
    comparisons: Comparison[];
    store: ArtifactStore | null;
    mode: Mode;
    pin: Pin | null;
    boundaryOnly: boolean;
    side(): Side;
    level(side: Side): number;
    communityColour(side: Side, id: string | null | undefined): string;
    fileColour(side: Side, id: string): string;
    selectTarget(t: Target): void;
    focus(t: Target): void;
    setMode(m: Mode): void;
    clearPin(): void;
    setBoundaryOnly(v: boolean): void;
    copyPin(): void;
}
type Section = 'overview' | 'communities' | 'files' | 'seams' | 'islands' | 'history' | 'pinned';
const SECTIONS: { id: Section; label: string; icon: string }[] = [
    { id: 'overview', label: 'Overview', icon: 'telescope' }, { id: 'communities', label: 'Communities', icon: 'orbit' }, { id: 'files', label: 'Files', icon: 'file-text' },
    { id: 'seams', label: 'Seams', icon: 'git-merge' }, { id: 'islands', label: 'Islands', icon: 'shapes' }, { id: 'history', label: 'History', icon: 'history' }, { id: 'pinned', label: 'Pinned', icon: 'pin' },
];
export const targetKey = (t: Target | null) => !t ? null : t.kind === 'file' ? `file:${t.side}:${t.id}` : t.kind === 'community' ? `community:${t.side}:${t.id}` : t.kind === 'scope' ? `scope:${t.side}:${t.key}` : t.kind === 'history' ? `history:${t.index}` : null;
export class Sidebar {
    readonly root: HTMLElement;
    private search!: HTMLInputElement;
    private tabs!: HTMLElement;
    private body!: HTMLElement;
    private section: Section = 'overview';
    private selected: string | null = null;
    private fileLimit = 80;
    constructor(parent: HTMLElement, private host: SidebarHost) {
        this.root = el(parent, 'aside', 'gd-sidebar');
        this.root.setAttribute('aria-label', 'Gordian navigation');
        const brand = el(this.root, 'header', 'gd-brand');
        const mark = el(brand, 'span', 'gd-brand-mark'); mark.setAttribute('aria-hidden', 'true');
        const words = el(brand, 'div', 'gd-brand-words');
        el(words, 'strong', undefined, 'Gordian');
        el(words, 'span', 'gd-brand-sub', 'Observatory');
        const box = el(this.root, 'label', 'gd-search');
        icon(box, 'search');
        this.search = el(box, 'input');
        this.search.type = 'search'; this.search.placeholder = 'Search files, communities…'; this.search.setAttribute('aria-label', 'Search architecture');
        this.search.addEventListener('input', () => this.render());
        this.search.addEventListener('keydown', e => {
            if (e.key === 'Enter') { e.preventDefault(); (this.body.querySelector('.gd-nav-row') as HTMLElement | null)?.click(); }
            if (e.key === 'Escape') { e.stopPropagation(); this.search.value = ''; this.render(); }
        });
        this.tabs = el(this.root, 'nav', 'gd-sections');
        this.body = el(this.root, 'div', 'gd-side-body');
    }
    focusSearch() { this.search.focus(); this.search.select(); }
    show(s: Section) { this.section = s; this.search.value = ''; this.render(); }
    refresh() { this.render(); }
    /** Highlight the row for the selected object if it is in the current section. */
    select(key: string | null) {
        this.selected = key;
        this.body.querySelectorAll('.gd-nav-row.is-selected').forEach(x => x.classList.remove('is-selected'));
        if (!key) return;
        const row = this.body.querySelector(`[data-key="${CSS.escape(key)}"]`);
        if (row) { row.classList.add('is-selected'); row.scrollIntoView({ block: 'nearest' }); }
    }
    private available(): Section[] {
        const o = this.host.obs[this.host.side()];
        return SECTIONS.map(s => s.id).filter(s => s === 'seams' ? !!o?.facts.scopes.some(x => x.kind === 'seam') : s === 'islands' ? !!o?.facts.scopes.some(x => x.kind === 'island') : s === 'history' ? this.host.comparisons.length > 0 : s === 'pinned' ? !!this.host.pin : true);
    }
    private render() {
        const o = this.host.obs[this.host.side()];
        this.tabs.replaceChildren(); this.body.replaceChildren();
        if (!o) return;
        const avail = this.available();
        if (!avail.includes(this.section)) this.section = 'overview';
        const q = this.search.value.trim().toLowerCase();
        this.tabs.hidden = !!q;
        for (const s of SECTIONS.filter(x => avail.includes(x.id))) toggle(button(this.tabs, { label: s.label, icon: s.icon, cls: 'gd-section-tab', action: () => this.show(s.id) }), s.id === this.section);
        if (q) this.results(o, q);
        else ({ overview: () => this.overview(o), communities: () => this.communities(o), files: () => this.files(o), seams: () => this.scopes(o, 'seam'), islands: () => this.scopes(o, 'island'), history: () => this.history(), pinned: () => this.pinned(o) })[this.section]();
        this.select(this.selected);
    }
    private heading(title: string, note?: string) { const h = el(this.body, 'div', 'gd-side-head'); el(h, 'h2', undefined, title); if (note) el(h, 'p', 'gd-note', note); return h; }
    private row(parent: HTMLElement, opts: { key: string | null; label: string; meta?: string; dot?: string; bar?: number; target: Target; title?: string }) {
        const r = el(parent, 'button', 'gd-nav-row'); r.type = 'button';
        if (opts.key) r.dataset.key = opts.key;
        if (opts.dot) { const d = el(r, 'span', 'gd-dot'); d.style.setProperty('--gd-dot', opts.dot); }
        const text = el(r, 'span', 'gd-nav-text');
        el(text, 'span', 'gd-nav-label', opts.label);
        if (opts.meta) el(text, 'span', 'gd-nav-meta', opts.meta);
        if (opts.bar !== undefined) { const t = el(text, 'span', 'gd-nav-bar'); const f = el(t, 'span'); f.style.width = `${Math.max(2, opts.bar * 100)}%`; if (opts.dot) f.style.background = opts.dot; }
        r.title = opts.title ?? opts.label;
        r.addEventListener('click', () => this.host.selectTarget(opts.target));
        r.addEventListener('dblclick', () => this.host.focus(opts.target));
        return r;
    }
    private overview(o: Observation) {
        const side = o.side, level = this.host.level(side), w = M.workspaceSummary(o, level);
        this.heading(o.facts.revision ? `Revision ${o.facts.revision.slice(0, 10)}` : 'Workspace', `${side === 'before' ? 'Baseline' : this.host.obs.before ? 'Current' : 'Captured'} snapshot · ${M.LENS_NAMES[o.facts.projection.lens] ?? o.facts.projection.lens} dependencies`);
        C.hero(this.body, [{ label: 'Files', value: fmt(w.files) }, { label: 'Lines of code', value: fmt(w.lines), hint: w.unavailableLines ? `${w.unavailableLines} files without source measurements` : undefined }, { label: 'Dependencies', value: fmt(w.dependencies), hint: 'Directed file-to-file dependencies' }, { label: 'Communities', value: fmt(w.communities), hint: `${w.singletons} single-file groups not counted` }]).classList.add('is-compact');
        const languages = new Map<string,number>();
        for (const f of o.facts.files) languages.set(f.language, (languages.get(f.language) ?? 0) + 1);
        const langs = el(this.body, 'section', 'gd-side-section');
        el(langs, 'h3', undefined, 'Languages');
        C.ranked(langs, [...languages].sort((a,b) => b[1]-a[1] || a[0].localeCompare(b[0])).map(([name,value]) => ({ label: languageName(name), value, dot: languageColour(name) })), { unit: 'files' });
        const roles = el(this.body, 'section', 'gd-side-section');
        el(roles, 'h3', undefined, 'File roles');
        C.ranked(roles, w.roles.map(r => ({ label: r.label, value: r.value })), { unit: 'files', limit: 8 });
        const st = el(this.body, 'section', 'gd-side-section');
        el(st, 'h3', undefined, 'Build participation');
        C.ranked(st, w.status.map(s => ({ label: M.statusName(s.label), value: s.value })), { unit: 'files' });
        const cov = el(this.body, 'section', 'gd-side-section');
        el(cov, 'h3', undefined, 'Analysis limitations');
        el(cov, 'p', 'gd-note', o.facts.coverage.status === 'partial_static' ? 'Static analysis of the captured build. Some relationships may not be observed; absence is not proof of independence.' : `Coverage: ${o.facts.coverage.status.replace(/_/g, ' ')}.`);
        if (o.facts.coverage.limitations.length) { const ul = el(details(cov, `Details (${o.facts.coverage.limitations.length})`), 'ul', 'gd-bullets'); for (const l of o.facts.coverage.limitations) el(ul, 'li', undefined, l); }
        for (const [name, descriptor] of Object.entries(o.facts.producers)) {
            const captures = (descriptor as { captures?: Record<string,{status:string;coverage:Record<string,number>;omitted_units:unknown[]}> }).captures;
            if (!captures) continue;
            const section = details(cov, languageName(name) + ' coverage');
            for (const [scope,report] of Object.entries(captures)) {
                el(section, 'strong', undefined, scope);
                el(section, 'p', 'gd-note', `${report.status.replace(/_/g, ' ')} · ${fmt(report.coverage.resolution_unresolved ?? null)} unresolved · ${report.omitted_units.length} omitted scopes`);
            }
        }
        for (const [name, report] of Object.entries(o.facts.boundary_resolution ?? {})) {
            const section = details(cov, M.kindName(name)+' boundary coverage');
            const c = report.coverage;
            el(section, 'p', 'gd-note', `${fmt(c.considered)} considered · ${fmt(c.contract)} contracts · ${fmt(c.indirect)} indirect · ${fmt(c.unresolved)} unresolved`);
        }
        const tech = details(this.body, 'Technical details');
        const dl = el(tech, 'dl', 'gd-kv');
        for (const [k, v] of [['Snapshot', o.facts.snapshot_fingerprint], ['Analysis', o.facts.analysis_id], ['Audit', o.facts.audit_id ?? 'none'], ['Export catalog', this.host.store?.generation ?? '—'], ['Partition levels', String(o.facts.levels.length)], ['Algorithm', String(o.facts.analysis_config.algorithm ?? '—')]]) { el(dl, 'dt', undefined, k); el(dl, 'dd', 'gd-mono', v); }
    }
    private communities(o: Observation) {
        const side = o.side, level = this.host.level(side), groups = [...(o.facts.levels[level] ?? [])].sort((a, b) => b.members.length - a.members.length || a.label.localeCompare(b.label));
        const multi = groups.filter(g => g.members.length > 1), single = groups.filter(g => g.members.length === 1), max = Math.max(1, ...multi.map(g => g.members.length));
        this.heading('Communities', `${plural(multi.length, 'community', 'communities')} at level ${level + 1} of ${o.facts.levels.length}. Groups of files that depend on each other more than on the rest.`);
        const list = el(this.body, 'div', 'gd-nav-list');
        for (const g of multi) this.row(list, { key: `community:${side}:${g.id}`, label: g.label, meta: `${plural(g.members.length, 'file')} · ${fmt(g.metrics.source_lines ?? null)} lines`, dot: this.host.communityColour(side, g.id), bar: g.members.length / max, target: { kind: 'community', side, id: g.id, level } });
        if (single.length) {
            const d = details(this.body, `Single-file groups (${single.length})`);
            const l = el(d, 'div', 'gd-nav-list');
            for (const g of single) { const f = o.files.get(g.members[0]); this.row(l, { key: `file:${side}:${g.members[0]}`, label: M.fileName(f), meta: f ? M.directory(f) : '', dot: this.host.fileColour(side, g.members[0]), target: { kind: 'file', side, id: g.members[0] } }); }
        }
    }
    private files(o: Observation) {
        const side = o.side, files = [...o.facts.files].sort((a, b) => a.path.localeCompare(b.path));
        this.heading('Files', `${plural(files.length, 'file')}. Double-click to focus in the map.`);
        const list = el(this.body, 'div', 'gd-nav-list');
        let dir = '';
        for (const f of files.slice(0, this.fileLimit)) {
            const d = M.directory(f);
            if (d !== dir) { dir = d; el(list, 'div', 'gd-nav-group', d || '/'); }
            this.row(list, { key: `file:${side}:${f.id}`, label: M.fileName(f), meta: `${languageName(f.language)} · ${fmt(f.lines)} lines${f.isolated ? ' · no dependencies observed' : ''}`, dot: this.host.fileColour(side, f.id), target: { kind: 'file', side, id: f.id }, title: f.path });
        }
        if (files.length > this.fileLimit) button(this.body, { label: `Show more (${files.length - this.fileLimit} remaining)`, icon: 'chevrons-down', cls: 'gd-quiet gd-wide', action: () => { this.fileLimit += 200; this.render(); } });
    }
    private scopes(o: Observation, kind: 'seam' | 'island') {
        const side = o.side, rows = o.facts.scopes.filter(s => s.kind === kind), budget = o.facts.audit_config?.budget as number | undefined;
        this.heading(kind === 'seam' ? 'Seams' : 'Review islands', kind === 'seam' ? 'Observed boundaries between pairs of communities.' : `Bounded groups of files for review${budget ? `, up to ${fmt(budget)} lines each` : ''}.`);
        const list = el(this.body, 'div', 'gd-nav-list');
        for (const s of rows) {
            const measured = M.sourceLines(s.members.map(i => o.files.get(i))), lines = measured.lines;
            this.row(list, { key: `scope:${side}:${s.key}`, label: s.label, meta: `${plural(s.members.length, 'file')} · ${fmt(lines)} lines${measured.unavailable ? ' (incomplete source)' : ''}`, bar: kind === 'island' && budget && lines !== null && !measured.unavailable ? Math.min(1, lines / budget) : undefined, target: { kind: 'scope', side, key: s.key } });
        }
    }
    private history() {
        this.heading('History', 'Two captured snapshots compared by Core. No intermediate states are implied.');
        const seg = el(this.body, 'div', 'gd-segmented gd-wide');
        for (const [m, label] of [['before', 'Baseline'], ['delta', 'Changes'], ['after', 'Current']] as const) toggle(button(seg, { label, action: () => this.host.setMode(m) }), this.host.mode === m);
        const list = el(this.body, 'div', 'gd-nav-list');
        this.host.comparisons.forEach((c, n) => {
            const added = c.inventory.filter(r => r.status === 'added').length, modified = c.inventory.filter(r => r.status === 'modified').length, deps = c.dependencies.filter(r => r.status !== 'retained').length;
            this.row(list, { key: `history:${n}`, label: c.scope.kind === 'workspace' ? 'Whole workspace' : `Fixed ${c.scope.kind}`, meta: `${added} added · ${modified} modified files · ${deps} dependency changes`, target: { kind: 'history', index: n } });
        });
    }
    private pinned(o: Observation) {
        const p = this.host.pin;
        if (!p) return;
        this.heading('Pinned investigation', p.label);
        const row = el(this.body, 'div', 'gd-row');
        button(row, { label: 'Copy agent reference', icon: 'bot', cls: 'gd-primary', action: () => this.host.copyPin() });
        button(row, { label: 'Clear pinned scope', icon: 'x', text: 'Clear', action: () => this.host.clearPin() });
        check(this.body, 'Boundary dependencies only', this.host.boundaryOnly, v => this.host.setBoundaryOnly(v), 'Dim dependencies inside the scope');
        const members = p.comparisonIndex !== undefined ? this.host.comparisons[p.comparisonIndex].scope[o.side] : p.side === o.side ? p.members : [];
        el(this.body, 'p', 'gd-note', `${plural(members.length, 'file')} in this snapshot.`);
        const list = el(this.body, 'div', 'gd-nav-list');
        for (const i of members) { const f = o.files.get(i); this.row(list, { key: `file:${o.side}:${i}`, label: M.fileName(f, i.slice(0, 12)), meta: f ? M.directory(f) : '', dot: this.host.fileColour(o.side, i), target: { kind: 'file', side: o.side, id: i } }); }
    }
    private results(o: Observation, q: string) {
        const side = o.side, level = this.host.level(side), match = (s: string) => s.toLowerCase().includes(q);
        const list = el(this.body, 'div', 'gd-nav-list');
        let n = 0;
        const group = (title: string) => el(list, 'div', 'gd-nav-group', title);
        if (/^[0-9a-f]{64}$/.test(q)) {
            group('Exact reference');
            if (o.files.has(q)) { this.row(list, { key: null, label: M.fileName(o.files.get(q)), meta: 'File reference', target: { kind: 'file', side, id: q } }); n++; }
        }
        const comms = o.facts.levels.flatMap((gs, l) => gs.filter(g => g.members.length > 1 && (match(g.label) || g.id.includes(q))).map(g => ({ g, l }))).slice(0, 20);
        if (comms.length) { group('Communities'); for (const { g, l } of comms) { this.row(list, { key: `community:${side}:${g.id}`, label: g.label, meta: `${plural(g.members.length, 'file')} · level ${l + 1}`, dot: l === level ? this.host.communityColour(side, g.id) : undefined, target: { kind: 'community', side, id: g.id, level: l } }); n++; } }
        const files = o.facts.files.filter(f => match(f.path) || f.modules.some(m => match(m.join('::')))).sort((a, b) => Number(!match(M.fileName(a))) - Number(!match(M.fileName(b))) || a.path.length - b.path.length).slice(0, 60);
        if (files.length) { group('Files'); for (const f of files) { this.row(list, { key: `file:${side}:${f.id}`, label: M.fileName(f), meta: M.directory(f), dot: this.host.fileColour(side, f.id), target: { kind: 'file', side, id: f.id }, title: f.path }); n++; } }
        const scopes = o.facts.scopes.filter(s => match(s.label));
        if (scopes.length) { group('Seams and islands'); for (const s of scopes) { this.row(list, { key: `scope:${side}:${s.key}`, label: s.label, meta: s.kind === 'seam' ? 'Seam' : 'Review island', target: { kind: 'scope', side, key: s.key } }); n++; } }
        if (!n) el(this.body, 'p', 'gd-empty', 'No matches. Try part of a file name, module path or community name.');
    }
}
