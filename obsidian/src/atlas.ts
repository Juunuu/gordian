/** Pure display cut over the immutable directed file pairs. Topology only:
 * coordinates come from the live layout, so changing the cut never moves files. */
import { Community, Comparison, FileFact, Overview, Pair, Side, pairKey, invariant } from './artifacts';
export type { Vec, Positions } from './physics';
export type Mode = 'before' | 'after' | 'delta';
export type Representative = {
    key: string;
    id: string;
    level: number | null;
    label: string;
    /** Visible member files. Its position is their live centroid. */
    members: string[];
    kind: 'community' | 'file';
    colour: string;
    /** World radius. Files: uniform, or √lines (area ∝ lines of code). Communities: √members (area ∝ files). */
    size: number;
    side: Side;
    ghost: boolean;
    halo: boolean;
    status: string | null;
    relevant: boolean;
};
export type VisibleEdge = {
    key: string;
    from: string;
    to: string;
    pairs: { side: Side; pair: Pair }[];
    status: string;
    relevant: boolean;
    boundary: boolean;
    /** Sum of canonical relationship records over the aggregated pairs. */
    evidence: number;
};
/** An expanded community: drawn as a soft nebula behind its visible members. */
export type Group = { key: string; id: string; level: number; label: string; members: string[]; colour: string; side: Side };
export type Atlas = {
    nodes: Representative[];
    edges: VisibleEdge[];
    groups: Group[];
    internal: number;
    hidden: number;
    total: number;
    mode: Mode;
};
export type CutState = {
    level: number;
    /** Explicit user intent wins over semantic zoom. Missing means automatic. */
    manual: Map<string, boolean>;
    /** Semantic-zoom expansion; same effect, separately reversible. */
    auto: Set<string>;
    roles: Set<string>;
    languages?: Set<string>;
    colourBy?: 'community' | 'language';
    includeInactive: boolean;
    scope: Set<string> | null;
    boundaryOnly: boolean;
    integrationOnly?: boolean;
    size: 'uniform' | 'lines';
    allFiles: boolean;
    /** Transient file selection: reveal ancestor paths without changing manual expansion. */
    disclose?: ReadonlySet<string>;
};
export const groupKey = (level: number, id: string) => `community:${level}:${id}`;
export const fileKey = (id: string) => 'file:' + id;
export const isExpanded = (state: CutState, key: string) => state.allFiles || (state.manual.get(key) ?? state.auto.has(key));
export const NEUTRAL = '#9aa7c0';
export function hash(s: string) { let h = 2166136261; for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); return h >>> 0; }
export function hsl(h: number, s: number, l: number) {
    const k = (n: number) => (n + h / 30) % 12, a = s * Math.min(l, 1 - l);
    const f = (n: number) => Math.round(255 * (l - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1)))).toString(16).padStart(2, '0');
    return '#' + f(0) + f(8) + f(4);
}
/** Deterministic, maximally separated hues: communities at the displayed level are
 * ranked by member count (then id) and stepped by the golden angle. Singletons are neutral. */
export function palette(o: Overview, level: number): Map<string, { hue: number; colour: string }> {
    const groups = [...(o.levels[level] ?? [])].filter(g => g.members.length > 1).sort((a, b) => b.members.length - a.members.length || a.id.localeCompare(b.id));
    return new Map(groups.map((g, i) => { const hue = (205 + i * 137.508) % 360; return [g.id, { hue, colour: hsl(hue, .78, .67) }]; }));
}
export const languageName = (language: string) => ({ rust: 'Rust', ecmascript: 'ECMAScript', javascript: 'JavaScript', typescript: 'TypeScript', python: 'Python' } as Record<string,string>)[language] ?? language;
export const languageColour = (language: string) => ({ rust: '#e89055', javascript: '#e0c04f', typescript: '#539bed', python: '#64b8a5' } as Record<string,string>)[language] ?? hsl(hash(language) % 360, .72, .65);
export function roleVisible(f: FileFact, state: Pick<CutState, 'includeInactive' | 'roles' | 'languages'>) { return (state.includeInactive || f.status !== 'inactive') && (!state.languages || state.languages.has(f.language)) && Object.keys(f.roles).some(r => state.roles.has(r)); }
export function fileSize(f: FileFact, size: CutState['size']) { return size === 'lines' && f.lines !== null ? Math.max(1.5, Math.min(6.5, 1.1 + Math.sqrt(f.lines) * .085)) : 2.3; }
export const communitySize = (members: number) => 2.6 + Math.sqrt(members) * 1.15;

export function buildCut(o: Overview, state: CutState, side: Side = 'after', membership?: Map<string, Community>[]): Atlas {
    const level = Math.min(state.level, o.levels.length - 1), files = new Map(o.files.map(f => [f.id, f])), visible = new Set(o.files.filter(f => roleVisible(f, state)).map(f => f.id));
    const representatives = new Map<string, string>(), nodes: Representative[] = [], groups: Group[] = [];
    const relevant = (ids: string[]) => !state.scope || ids.some(i => state.scope!.has(i));
    const colours = palette(o, level);
    const byMember = membership ?? o.levels.map(gs => new Map(gs.flatMap(g => g.members.map(i => [i, g] as const))));
    const leaf = (i: string, colour: string) => {
        if (!visible.has(i)) return;
        const f = files.get(i)!, key = fileKey(i);
        invariant(!representatives.has(i), 'Duplicate visible representative');
        representatives.set(i, key);
        nodes.push({ key, id: i, kind: 'file', level: null, label: f.path.split('/').at(-1)!, members: [i], colour: state.colourBy === 'language' ? languageColour(f.language) : f.isolated ? NEUTRAL : colour, size: fileSize(f, state.size), side, ghost: false, halo: f.isolated, status: null, relevant: relevant([i]) });
    };
    const open = (key: string) => isExpanded(state, key);
    function visit(g: Community, l: number, colour: string, hue: number | null) {
        const members = g.members.filter(i => visible.has(i));
        if (!members.length) return;
        const key = groupKey(l, g.id);
        if (members.length === 1) { members.forEach(i => leaf(i, colour)); return; }
        if (!open(key) && !members.some(i => state.disclose?.has(i))) {
            for (const i of members) { invariant(!representatives.has(i), 'Duplicate visible representative'); representatives.set(i, key); }
            nodes.push({ key, id: g.id, level: l, label: g.label, members, kind: 'community', colour, size: communitySize(members.length), side, ghost: false, halo: false, status: null, relevant: relevant(members) });
            return;
        }
        groups.push({ key, id: g.id, level: l, label: g.label, members, colour, side });
        if (l === 0) { members.forEach(i => leaf(i, colour)); return; }
        const children = new Map<string, Community>();
        for (const i of members) { const child = byMember[l - 1].get(i)!; children.set(child.id, child); }
        // Sub-communities share the parent's hue family so the constellation stays recognisable.
        const kids = [...children.values()].sort((a, b) => b.members.length - a.members.length || a.id.localeCompare(b.id));
        kids.forEach((child, n) => visit(child, l - 1, hue === null ? colour : hsl((hue + (n % 2 ? 1 : -1) * Math.ceil(n / 2) * 11 + 360) % 360, .74, .62 + (n % 3) * .05), hue));
    }
    for (const g of o.levels[level] ?? []) { const c = colours.get(g.id); visit(g, level, c?.colour ?? NEUTRAL, c?.hue ?? null); }
    for (const i of visible) if (!representatives.has(i)) leaf(i, NEUTRAL);
    const edges = new Map<string, VisibleEdge>();
    let internal = 0, hidden = 0;
    for (const p of o.pairs) {
        if (state.integrationOnly && !p.boundaries?.length) { hidden++; continue; }
        const from = representatives.get(p.source), to = representatives.get(p.target);
        if (!from || !to) { hidden++; continue; }
        if (from === to) { internal++; continue; }
        const k = pairKey(from, to);
        let e = edges.get(k);
        if (!e) { e = { key: k, from, to, pairs: [], status: 'observed', relevant: false, boundary: false, evidence: 0 }; edges.set(k, e); }
        e.pairs.push({ side, pair: p });
        e.boundary ||= !!p.boundaries?.length;
        e.evidence += p.count;
        const a = state.scope?.has(p.source) ?? false, b = state.scope?.has(p.target) ?? false;
        e.relevant ||= !state.scope || (state.boundaryOnly ? a !== b : a || b);
    }
    invariant([...edges.values()].reduce((n, e) => n + e.pairs.length, 0) + hidden + internal === o.pairs.length, 'Visible pair conservation failed');
    return { nodes, edges: [...edges.values()], groups, internal, hidden, total: o.pairs.length, mode: side };
}
/** Delta is deliberately a file-scale view. No historical community identity is inferred.
 * Corresponding files share coordinates, not canonical IDs; each observed edge retains its side. */
export function buildDelta(before: Overview, after: Overview, c: Comparison, state: CutState, scopeBefore: Set<string> | null, scopeAfter: Set<string> | null): Atlas {
    const b = buildCut(before, { ...state, scope: scopeBefore, allFiles: true, colourBy: 'community' }, 'before'), a = buildCut(after, { ...state, scope: scopeAfter, allFiles: true, colourBy: 'community' }, 'after');
    const nodes = new Map(a.nodes.map(n => [n.key, n]));
    const rev = new Map(Object.entries(c.file_correspondence));
    const beforeKeys = new Map<string, string>();
    const afterKeys = new Map(a.nodes.map(n => [n.id, n.key]));
    for (const n of b.nodes) {
        const j = rev.get(n.id), target = j && afterKeys.get(j);
        if (target) { beforeKeys.set(n.id, target); nodes.get(target)!.relevant ||= n.relevant; }
        else { const key = 'baseline:' + n.id; beforeKeys.set(n.id, key); nodes.set(key, { ...n, key, ghost: true }); }
    }
    for (const r of c.inventory) {
        if (r.after && afterKeys.has(r.after)) nodes.get(afterKeys.get(r.after)!)!.status = r.status;
        else if (r.before && beforeKeys.has(r.before)) nodes.get(beforeKeys.get(r.before)!)!.status = r.status;
    }
    const bPairs = new Map(before.pairs.map(p => [pairKey(p.source, p.target), p])), aPairs = new Map(after.pairs.map(p => [pairKey(p.source, p.target), p]));
    const edges: VisibleEdge[] = [];
    let hidden = 0, total = 0;
    // Status comes from the whole-workspace Core comparison; scoped highlighting is independent.
    for (const r of c.dependencies) {
        const ps: VisibleEdge['pairs'] = [];
        let from: string | undefined, to: string | undefined, relevance = false, evidence = 0;
        for (const [side, s, keys, pairs, scope] of [['before', r.before, beforeKeys, bPairs, scopeBefore], ['after', r.after, afterKeys, aPairs, scopeAfter]] as const) {
            if (!s) continue;
            total++;
            const p = pairs.get(pairKey(...s))!;
            if (state.integrationOnly && !p.boundaries?.length) { hidden++; continue; }
            const x = keys.get(p.source), y = keys.get(p.target);
            if (!x || !y) { hidden++; continue; }
            from = x; to = y;
            ps.push({ side, pair: p });
            evidence = Math.max(evidence, p.count);
            const m = scope?.has(p.source) ?? false, n = scope?.has(p.target) ?? false;
            relevance ||= !scope || (state.boundaryOnly ? m !== n : m || n);
        }
        if (from && to && ps.length) edges.push({ key: 'delta:' + (r.before ? pairKey(...r.before) : '-') + ':' + (r.after ? pairKey(...r.after) : '-'), from, to, pairs: ps, status: r.status, relevant: relevance, boundary: ps.some(x => !!x.pair.boundaries?.length), evidence });
    }
    return { nodes: [...nodes.values()], edges, groups: [], internal: 0, hidden, total, mode: 'delta' };
}
