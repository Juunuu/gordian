/** Lightweight SVG charts. Text uses ink tokens; colour carries direction or
 * identity alongside a visible label, never alone. Every mark has a tooltip. */
import { el, fmt } from './ui';
const NS = 'http://www.w3.org/2000/svg';
type Attrs = Record<string, string | number>;
function svg<K extends keyof SVGElementTagNameMap>(parent: Element, tag: K, attrs: Attrs = {}, text?: string): SVGElementTagNameMap[K] {
    const e = parent.ownerDocument!.createElementNS(NS, tag) as SVGElementTagNameMap[K];
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
    if (text !== undefined) e.textContent = text;
    parent.appendChild(e);
    return e;
}
const tip = (parent: Element, text: string) => svg(parent, 'title', {}, text);
export type Row = { label: string; value: number | null; hint?: string; dot?: string; action?: () => void; split?: [number, number] };
/** Ranked horizontal bars. With `split`, each bar shows incoming | outgoing segments. */
export function ranked(parent: HTMLElement, rows: Row[], opts: { unit?: string; max?: number; limit?: number; empty?: string; legend?: [string, string] } = {}) {
    const wrap = el(parent, 'div', 'gd-ranked');
    if (opts.legend) legend(wrap, [{ label: opts.legend[0], cls: 'in' }, { label: opts.legend[1], cls: 'out' }]);
    const shown = rows.slice(0, opts.limit ?? 10);
    if (!shown.length) { el(wrap, 'p', 'gd-empty', opts.empty ?? 'Nothing observed.'); return wrap; }
    const max = opts.max ?? Math.max(1, ...shown.map(r => r.value ?? 0));
    for (const r of shown) {
        const row = el(wrap, r.action ? 'button' : 'div', 'gd-rank-row');
        if (r.action) { (row as HTMLButtonElement).type = 'button'; row.addEventListener('click', r.action); }
        const head = el(row, 'div', 'gd-rank-head');
        if (r.dot) { const d = el(head, 'span', 'gd-dot'); d.style.setProperty('--gd-dot', r.dot); }
        el(head, 'span', 'gd-rank-label', r.label).title = r.hint ?? r.label;
        el(head, 'span', 'gd-rank-value', r.value === null ? '—' : fmt(r.value) + (opts.unit ? ' ' + opts.unit : ''));
        const track = el(row, 'div', 'gd-rank-track');
        const tipText = r.split ? `${r.label}: ${fmt(r.split[0])} ${opts.legend?.[0] ?? 'in'}, ${fmt(r.split[1])} ${opts.legend?.[1] ?? 'out'}` : `${r.label}: ${r.value === null ? 'not available' : fmt(r.value)}${opts.unit ? ' ' + opts.unit : ''}`;
        track.title = tipText;
        if (r.split) {
            for (const [v, cls] of [[r.split[0], 'in'], [r.split[1], 'out']] as const) if (v > 0) { const s = el(track, 'span', 'gd-rank-fill gd-' + cls); s.style.width = `${v / max * 100}%`; }
        } else if (r.value !== null) { const s = el(track, 'span', 'gd-rank-fill'); s.style.width = `${Math.max(.5, r.value / max * 100)}%`; }
    }
    if (rows.length > shown.length) el(wrap, 'p', 'gd-more', `+ ${(rows.length - shown.length).toLocaleString()} more`);
    return wrap;
}
export function legend(parent: HTMLElement, items: { label: string; cls?: string; colour?: string }[]) {
    const l = el(parent, 'div', 'gd-legend');
    for (const i of items) { const s = el(l, 'span', 'gd-legend-item'); const k = el(s, 'span', 'gd-key' + (i.cls ? ' gd-' + i.cls : '')); if (i.colour) k.style.background = i.colour; el(s, 'span', undefined, i.label); }
    return l;
}
/** One proportional bar of labelled segments (composition). Segment order is fixed by the caller. */
export function stack(parent: HTMLElement, segments: { label: string; value: number; cls?: string; colour?: string }[], unit = '') {
    const wrap = el(parent, 'div', 'gd-stack');
    const total = segments.reduce((n, s) => n + s.value, 0);
    const bar = el(wrap, 'div', 'gd-stack-bar');
    if (!total) { el(wrap, 'p', 'gd-empty', 'Nothing observed.'); return wrap; }
    for (const s of segments) if (s.value > 0) { const seg = el(bar, 'span', 'gd-stack-seg' + (s.cls ? ' gd-' + s.cls : '')); seg.style.flexGrow = String(s.value); if (s.colour) seg.style.background = s.colour; seg.title = `${s.label}: ${fmt(s.value)}${unit} (${Math.round(s.value / total * 100)}%)`; }
    const keys = el(wrap, 'div', 'gd-legend');
    for (const s of segments) { const k = el(keys, 'span', 'gd-legend-item'); const key = el(k, 'span', 'gd-key' + (s.cls ? ' gd-' + s.cls : '')); if (s.colour) key.style.background = s.colour; el(k, 'span', undefined, s.label); el(k, 'strong', undefined, fmt(s.value)); }
    return wrap;
}
/** A 0–1 measurement with its definition. Null stays visibly unavailable. */
export function meter(parent: HTMLElement, label: string, value: number | null, display: string, definition: string, scale = 1) {
    const m = el(parent, 'div', 'gd-meter');
    const head = el(m, 'div', 'gd-meter-head');
    el(head, 'span', 'gd-meter-label', label);
    el(head, 'strong', 'gd-meter-value', value === null ? 'Not defined' : display);
    const track = el(m, 'div', 'gd-meter-track');
    if (value !== null) { const f = el(track, 'span', 'gd-meter-fill'); f.style.width = `${Math.min(100, value / scale * 100)}%`; }
    track.title = value === null ? 'Not defined for this scope (for example, a single file or no boundary dependencies)' : `${label}: ${display}`;
    el(m, 'p', 'gd-meter-def', definition);
    return m;
}
/** Before/after values on a shared scale per row, with a signed delta chip. */
export function paired(parent: HTMLElement, rows: { label: string; before: number | null; after: number | null; format?: (n: number | null) => string; definition?: string }[]) {
    const wrap = el(parent, 'div', 'gd-paired');
    legend(wrap, [{ label: 'Baseline', cls: 'before' }, { label: 'Current', cls: 'after' }]);
    for (const r of rows) {
        const f = r.format ?? (n => fmt(n));
        const row = el(wrap, 'div', 'gd-paired-row');
        const head = el(row, 'div', 'gd-paired-head');
        el(head, 'span', 'gd-paired-label', r.label).title = r.definition ?? r.label;
        const vals = el(head, 'span', 'gd-paired-values');
        el(vals, 'span', undefined, `${f(r.before)} → ${f(r.after)}`);
        if (r.before !== null && r.after !== null) {
            const d = r.after - r.before, chip = el(vals, 'span', 'gd-delta ' + (d > 0 ? 'is-up' : d < 0 ? 'is-down' : 'is-flat'));
            chip.textContent = d === 0 ? 'no change' : `${d > 0 ? '▲ +' : '▼ −'}${f(Math.abs(d))}`;
        }
        const max = Math.max(1e-9, Math.abs(r.before ?? 0), Math.abs(r.after ?? 0));
        for (const [v, cls] of [[r.before, 'before'], [r.after, 'after']] as const) {
            const t = el(row, 'div', 'gd-paired-track');
            t.title = `${cls === 'before' ? 'Baseline' : 'Current'}: ${f(v)}`;
            if (v !== null) { const s = el(t, 'span', 'gd-paired-fill gd-' + cls); s.style.width = `${Math.abs(v) / max * 100}%`; }
        }
    }
    return wrap;
}
export type EgoItem = { id: string; label: string; count: number; dot: string };
/** File neighbourhood: incoming files on the left flow into the file; outgoing on the right. */
export function ego(parent: HTMLElement, centre: { label: string; dot: string }, incoming: EgoItem[], outgoing: EgoItem[], open: (id: string) => void, limit = 7) {
    const wrap = el(parent, 'div', 'gd-ego');
    const ins = incoming.slice(0, limit), outs = outgoing.slice(0, limit), rows = Math.max(ins.length, outs.length, 1);
    const W = 640, rowH = 34, H = Math.max(120, rows * rowH + 28), cx = W / 2, cy = H / 2, colW = 200;
    const s = svg(wrap, 'svg', { viewBox: `0 0 ${W} ${H}`, class: 'gd-ego-svg', role: 'img', 'aria-label': `${centre.label}: ${incoming.length} incoming and ${outgoing.length} outgoing dependencies` });
    const defs = svg(s, 'defs');
    for (const k of ['in', 'out']) { const m = svg(defs, 'marker', { id: `gd-arrow-${k}`, viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, markerUnits: 'userSpaceOnUse', orient: 'auto-start-reverse' }); svg(m, 'path', { d: 'M0,1 L10,5 L0,9 z', class: `gd-arrowhead gd-${k}` }); }
    const max = Math.max(1, ...ins.map(i => i.count), ...outs.map(i => i.count));
    const y = (n: number, count: number) => cy + (n - (count - 1) / 2) * rowH;
    const item = (it: EgoItem, x: number, yy: number, side: 'in' | 'out') => {
        const g = svg(s, 'g', { class: 'gd-ego-item', tabindex: 0, role: 'button' });
        const x1 = side === 'in' ? x + 8 : cx + 34, x2 = side === 'in' ? cx - 34 : x - 8, y1 = side === 'in' ? yy : cy, y2 = side === 'in' ? cy : yy;
        svg(g, 'path', { d: `M${x1},${y1} C${(x1 + x2) / 2},${y1} ${(x1 + x2) / 2},${y2} ${x2},${y2}`, class: `gd-ego-link gd-${side}`, 'stroke-width': 1.2 + it.count / max * 3.2, 'marker-end': `url(#gd-arrow-${side})` });
        svg(g, 'circle', { cx: x, cy: yy, r: 4.5, fill: it.dot, class: 'gd-ego-dot' });
        const anchor = side === 'in' ? 'end' : 'start', tx = side === 'in' ? x - 10 : x + 10;
        svg(g, 'text', { x: tx, y: yy + 4.5, 'text-anchor': anchor, class: 'gd-ego-text' }, it.label.length > 26 ? it.label.slice(0, 25) + '…' : it.label);
        tip(g, `${it.label} — ${it.count.toLocaleString()} relationship records (${side === 'in' ? 'depends on this file' : 'this file depends on it'})`);
        g.addEventListener('click', () => open(it.id));
        g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(it.id); } });
    };
    ins.forEach((it, n) => item(it, colW, y(n, ins.length), 'in'));
    outs.forEach((it, n) => item(it, W - colW, y(n, outs.length), 'out'));
    svg(s, 'circle', { cx, cy, r: 26, class: 'gd-ego-centre', fill: centre.dot });
    svg(s, 'text', { x: cx, y: cy + 46, 'text-anchor': 'middle', class: 'gd-ego-caption' }, centre.label.length > 30 ? centre.label.slice(0, 29) + '…' : centre.label);
    if (!ins.length) svg(s, 'text', { x: colW, y: cy + 4, 'text-anchor': 'end', class: 'gd-ego-none' }, 'No incoming dependencies');
    if (!outs.length) svg(s, 'text', { x: W - colW, y: cy + 4, 'text-anchor': 'start', class: 'gd-ego-none' }, 'No outgoing dependencies');
    const notes: string[] = [];
    if (incoming.length > ins.length) notes.push(`${incoming.length - ins.length} more incoming`);
    if (outgoing.length > outs.length) notes.push(`${outgoing.length - outs.length} more outgoing`);
    if (notes.length) el(wrap, 'p', 'gd-more', notes.join(' · ') + ' — see the ranked list below');
    return wrap;
}
/** Seam flow: two communities and their dependencies in each direction. */
export function flow(parent: HTMLElement, a: { label: string; dot: string; files: number }, b: { label: string; dot: string; files: number }, ab: { pairs: number; evidence: number }, ba: { pairs: number; evidence: number }) {
    const wrap = el(parent, 'div', 'gd-flow');
    const W = 640, H = 210, ax = 120, bx = W - 120, cy = 105, max = Math.max(1, ab.pairs, ba.pairs);
    const s = svg(wrap, 'svg', { viewBox: `0 0 ${W} ${H}`, class: 'gd-flow-svg', role: 'img', 'aria-label': `${a.label} to ${b.label}: ${ab.pairs} dependencies; ${b.label} to ${a.label}: ${ba.pairs} dependencies` });
    const defs = svg(s, 'defs');
    for (const k of ['in', 'out']) { const m = svg(defs, 'marker', { id: `gd-flow-${k}`, viewBox: '0 0 10 10', refX: 6, refY: 5, markerWidth: 18, markerHeight: 18, markerUnits: 'userSpaceOnUse', orient: 'auto' }); svg(m, 'path', { d: 'M0,0 L10,5 L0,10 z', class: `gd-arrowhead gd-${k}` }); }
    const arc = (from: number, to: number, bend: number, v: { pairs: number; evidence: number }, cls: string, text: string) => {
        const g = svg(s, 'g');
        if (v.pairs) svg(g, 'path', { d: `M${from},${cy + bend * .25} Q${W / 2},${cy + bend} ${to},${cy + bend * .25}`, class: `gd-flow-arc gd-${cls}`, 'stroke-width': 2 + v.pairs / max * 12, 'marker-end': `url(#gd-flow-${cls})` });
        svg(g, 'text', { x: W / 2, y: cy + bend + (bend < 0 ? -14 : 24), 'text-anchor': 'middle', class: 'gd-flow-text' }, v.pairs ? `${text}: ${v.pairs.toLocaleString()} ${v.pairs === 1 ? 'dependency' : 'dependencies'} · ${v.evidence.toLocaleString()} records` : `${text}: none observed`);
        tip(g, `${text}: ${v.pairs} directed file pairs, ${v.evidence} relationship records`);
    };
    arc(ax + 40, bx - 40, -62, ab, 'out', 'A → B');
    arc(bx - 40, ax + 40, 62, ba, 'in', 'B → A');
    for (const [x, c, tag] of [[ax, a, 'A'], [bx, b, 'B']] as const) {
        const r = 18 + Math.min(18, Math.sqrt(c.files) * 4);
        svg(s, 'circle', { cx: x, cy, r, fill: c.dot, class: 'gd-flow-body' });
        svg(s, 'text', { x, y: cy + 5, 'text-anchor': 'middle', class: 'gd-flow-tag' }, tag);
    }
    const names = el(wrap, 'div', 'gd-flow-names');
    for (const [c, tag] of [[a, 'A'], [b, 'B']] as const) { const n = el(names, 'div'); const d = el(n, 'span', 'gd-dot'); d.style.setProperty('--gd-dot', c.dot); el(n, 'strong', undefined, `${tag} · ${c.label}`); el(n, 'small', undefined, `${c.files.toLocaleString()} participating files`); }
    return wrap;
}
/** Hero metrics: large values with short captions. */
export function hero(parent: HTMLElement, items: { label: string; value: string; hint?: string; cls?: string }[]) {
    const h = el(parent, 'div', 'gd-hero');
    for (const i of items) { const m = el(h, 'div', 'gd-hero-item' + (i.cls ? ' ' + i.cls : '')); el(m, 'strong', undefined, i.value); el(m, 'span', undefined, i.label); if (i.hint) m.title = i.hint; }
    return h;
}
