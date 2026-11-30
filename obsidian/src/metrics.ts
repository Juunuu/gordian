/** Transparent deterministic summaries over exported facts. No scores, no
 * inference: every value is a count or a Core-provided measurement. Missing
 * information is null, never zero. */
import type { Community, Context, FileFact, Overview, Pair } from './artifacts';
export type Facts = { facts: Overview; files: Map<string, FileFact>; incoming: Map<string, Pair[]>; outgoing: Map<string, Pair[]>; contexts: Map<string, Context>; owners?: Map<string, Community>[] };
export const ROLE_NAMES: Record<string, string> = { implementation: 'Implementation', 'integration-test': 'Integration tests', example: 'Examples', 'test-support': 'Test support', 'build-script': 'Build scripts', bench: 'Benchmarks', benchmark: 'Benchmarks', unknown: 'Unclassified' };
export const roleName = (r: string) => ROLE_NAMES[r] ?? r.replace(/[-_]/g, ' ').replace(/^./, c => c.toUpperCase());
export const STATUS_NAMES: Record<string, string> = { active: 'In the analysed build', isolated: 'In the analysed build · no dependencies observed', inactive: 'Outside the analysed build', referenced: 'Referenced from the analysed build' };
export const statusName = (s: string) => STATUS_NAMES[s] ?? s;
export const LENS_NAMES: Record<string, string> = { behaviour: 'Behaviour', structure: 'Structure', api: 'API surface', combined: 'All relationships' };
/** “Measured across …” phrase for a lens. */
export const lensPhrase = (lens: unknown) => ({ behaviour: 'behaviour relationships', structure: 'structural relationships', api: 'API-surface relationships', combined: 'all relationship kinds' } as Record<string, string>)[String(lens)] ?? 'the measurement view';
export const fileName = (f: FileFact | undefined, fallback = '') => f?.path.split('/').at(-1) ?? fallback;
export const directory = (f: FileFact) => f.path.split('/').slice(0, -1).join('/');

export function owners(o: Overview, level: number): Map<string, Community> {
    const m = new Map<string, Community>();
    for (const g of o.levels[Math.min(level, o.levels.length - 1)] ?? []) for (const i of g.members) m.set(i, g);
    return m;
}
export type Link = { file: string; direction: 'in' | 'out'; pair: Pair };
export type Neighbour = { id: string | null; label: string; inPairs: number; outPairs: number; inEvidence: number; outEvidence: number };
function neighbours(links: { other: string; direction: 'in' | 'out'; count: number }[], owner: Map<string, Community>): Neighbour[] {
    const by = new Map<string, Neighbour>();
    for (const l of links) {
        const g = owner.get(l.other), k = g?.id ?? '';
        const n = by.get(k) ?? { id: g?.id ?? null, label: g?.label ?? 'Not in a community', inPairs: 0, outPairs: 0, inEvidence: 0, outEvidence: 0 };
        if (l.direction === 'in') { n.inPairs++; n.inEvidence += l.count; } else { n.outPairs++; n.outEvidence += l.count; }
        by.set(k, n);
    }
    return [...by.values()].sort((a, b) => b.inPairs + b.outPairs - a.inPairs - a.outPairs || b.inEvidence + b.outEvidence - a.inEvidence - a.outEvidence || a.label.localeCompare(b.label));
}
export function fileSummary(o: Facts, id: string, level: number) {
    const incoming = o.incoming.get(id) ?? [], outgoing = o.outgoing.get(id) ?? [], owner = o.owners?.[Math.min(level, o.facts.levels.length - 1)] ?? owners(o.facts, level);
    const links: Link[] = [...incoming.map(pair => ({ file: pair.source, direction: 'in' as const, pair })), ...outgoing.map(pair => ({ file: pair.target, direction: 'out' as const, pair }))];
    const kinds = new Map<string, number>();
    for (const l of links) for (const k of l.pair.kinds) kinds.set(k, (kinds.get(k) ?? 0) + 1);
    const sum = (ps: Pair[]) => ps.reduce((n, p) => n + p.count, 0);
    return {
        incoming, outgoing,
        inEvidence: sum(incoming), outEvidence: sum(outgoing),
        community: owner.get(id) ?? null,
        /** Number of dependencies (directed file pairs) whose evidence includes each kind. */
        kinds: [...kinds].map(([kind, dependencies]) => ({ kind, dependencies })).sort((a, b) => b.dependencies - a.dependencies || a.kind.localeCompare(b.kind)),
        byCommunity: neighbours(links.map(l => ({ other: l.file, direction: l.direction, count: l.pair.count })), owner),
        ranked: [...links].sort((a, b) => b.pair.count - a.pair.count || a.direction.localeCompare(b.direction) || a.file.localeCompare(b.file)),
    };
}
export function communitySummary(o: Facts, g: Community, level: number) {
    const members = new Set(g.members), owner = o.owners?.[Math.min(level, o.facts.levels.length - 1)] ?? owners(o.facts, level), links: { other: string; direction: 'in' | 'out'; count: number }[] = [];
    let internal = 0, internalEvidence = 0, inEvidence = 0, outEvidence = 0;
    for (const p of o.facts.pairs) {
        const a = members.has(p.source), b = members.has(p.target);
        if (a && b) { internal++; internalEvidence += p.count; }
        else if (a) { links.push({ other: p.target, direction: 'out', count: p.count }); outEvidence += p.count; }
        else if (b) { links.push({ other: p.source, direction: 'in', count: p.count }); inEvidence += p.count; }
    }
    const files = g.members.map(i => o.files.get(i)!).filter(Boolean);
    const known = files.filter(f => f.lines !== null);
    const count = (key: (f: FileFact) => string[]) => { const m = new Map<string, number>(); for (const f of files) for (const k of new Set(key(f))) m.set(k, (m.get(k) ?? 0) + 1); return [...m].map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label)); };
    return {
        files,
        lines: known.length ? known.reduce((n, f) => n + f.lines!, 0) : null,
        unavailableLines: files.length - known.length,
        bytes: files.every(f => f.bytes !== null) ? files.reduce((n, f) => n + f.bytes!, 0) : null,
        internal, incoming: links.filter(l => l.direction === 'in').length, outgoing: links.filter(l => l.direction === 'out').length,
        internalEvidence, inEvidence, outEvidence,
        neighbours: neighbours(links, owner).filter(n => n.id !== g.id),
        /** Package of each file's active compilation contexts; files outside the analysed build are counted separately. */
        packages: count(f => f.active_contexts.length ? f.active_contexts.map(c => String(o.contexts.get(c)?.package ?? 'unknown package')) : ['outside the analysed build']),
        modules: count(f => f.modules.length ? f.modules.map(m => m.slice(0, 2).join('::')) : ['no module path']),
        roles: count(f => Object.keys(f.roles).map(roleName)),
        largest: [...known].sort((a, b) => b.lines! - a.lines! || a.path.localeCompare(b.path)),
    };
}
export function sourceLines(files: Iterable<FileFact | undefined>) {
    let lines = 0, known = 0, unavailable = 0;
    for (const f of files) { if (f?.lines == null) unavailable++; else { lines += f.lines; known++; } }
    return { lines: known ? lines : null, unavailable };
}
export function workspaceSummary(o: Facts, level: number) {
    const measured = sourceLines(o.facts.files), status = new Map<string, number>();
    for (const f of o.facts.files) status.set(f.status, (status.get(f.status) ?? 0) + 1);
    const groups = o.facts.levels[Math.min(level, o.facts.levels.length - 1)] ?? [];
    return {
        files: o.facts.files.length, lines: measured.lines, unavailableLines: measured.unavailable,
        dependencies: o.facts.pairs.length, evidence: o.facts.pairs.reduce((n, p) => n + p.count, 0),
        communities: groups.filter(g => g.members.length > 1).length, singletons: groups.filter(g => g.members.length === 1).length,
        status: [...status].map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value),
        roles: [...o.facts.files.reduce((m, f) => { for (const r of Object.keys(f.roles)) m.set(r, (m.get(r) ?? 0) + 1); return m; }, new Map<string, number>())].map(([label, value]) => ({ label: roleName(label), value })).sort((a, b) => b.value - a.value),
    };
}
export function contextName(c: Context | undefined) {
    if (!c) return 'Unknown build target';
    const kind = Array.isArray(c.target_kind) ? c.target_kind.join(', ') : '';
    return `${c.package ?? 'package'} · ${c.target_name ?? 'target'}${kind ? ` (${kind})` : ''}${c.test === true ? ' · test build' : ''}`;
}
/** Composition maps (kind → records) summed across directions. */
export function composition(...maps: (Record<string, number> | undefined)[]) {
    const m = new Map<string, number>();
    for (const r of maps) for (const [k, v] of Object.entries(r ?? {})) m.set(k, (m.get(k) ?? 0) + v);
    return [...m].map(([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label));
}
export const KIND_NAMES: Record<string, string> = { call: 'Calls', method: 'Method calls', field_reference: 'Field access', reference: 'References', type: 'Type use', import: 'Imports', reexport: 'Re-exports', implements: 'Trait impls', function_item_value: 'Function values', macro: 'Macro use' };
export const kindName = (k: string) => KIND_NAMES[k] ?? k.replace(/_/g, ' ');
export const HISTORY_STATUS: Record<string, string> = { retained: 'Unchanged', 'composition-changed': 'Evidence changed', 'observed-addition': 'Added', 'observed-removal': 'Removed', 'no-longer-observed': 'No longer observed', added: 'Added', removed: 'Removed', modified: 'Modified', unchanged: 'Unchanged', 'relocation-candidate': 'Possibly moved', ambiguous: 'Ambiguous match', 'unknown-content': 'Content unknown' };
export const historyName = (s: string) => HISTORY_STATUS[s] ?? s;
export function tally<T>(rows: T[], key: (r: T) => string) { const m = new Map<string, number>(); for (const r of rows) m.set(key(r), (m.get(key(r)) ?? 0) + 1); return m; }
