/** Read-only, content-checked export. No snapshot decoder or analytical engine. */
export type Side = 'before' | 'after';
export type Projection = {
    lens: string;
    contexts: string[] | null;
    kinds: string[] | null;
};
export type FileFact = {
    id: string;
    path: string;
    language: string;
    sha256: string | null;
    bytes: number | null;
    lines: number | null;
    available: boolean;
    roles: Record<string, string[]>;
    modules: string[][];
    note: string | null;
    source: string | null;
    relations: number;
    entities: number;
    status: string;
    isolated: boolean;
    active_contexts: string[];
};
export type Pair = {
    source: string;
    target: string;
    kinds: string[];
    contexts: string[];
    count: number;
    boundaries?: string[];
};
export type Community = {
    id: string;
    label: string;
    members: string[];
    key: string;
    metrics: Record<string, number | null>;
};
export type Scope = {
    key: string;
    id: string;
    kind: 'seam' | 'island';
    label: string;
    members: string[];
};
export type Context = {
    id: string;
    package?: string;
    producer: string;
    label: string;
    root?: string;
    [key: string]: unknown;
};
export type Overview = {
    schema: number;
    snapshot_fingerprint: string;
    projection: Projection;
    analysis_id: string;
    audit_id: string | null;
    level: number;
    files: FileFact[];
    pairs: Pair[];
    levels: Community[][];
    scopes: Scope[];
    analysis_config: Record<string, unknown>;
    audit_config: Record<string, unknown> | null;
    contexts: Context[];
    producers: Record<string, unknown>;
    boundary_resolution?: Record<string, {version: number; producers: string[]; coverage: {considered: number; contract: number; indirect: number; unresolved: number}}>;
    coverage: {
        status: string;
        limitations: string[];
        [key: string]: unknown;
    };
    capture_selection: Record<string, unknown>;
    revision: string | null;
};
type PairReference = [string, string];
export type ChangePair = {
    status: 'retained' | 'composition-changed' | 'observed-addition' | 'observed-removal' | 'no-longer-observed';
    before: PairReference | null;
    after: PairReference | null;
    limitations?: string[];
};
export type Comparison = {
    comparison_id: string;
    before_snapshot: string;
    after_snapshot: string;
    compared_projection: [
        Projection,
        Projection
    ];
    compatibility: {
        status: string;
        limitations: string[];
        coverage_warning: boolean;
    };
    file_correspondence: Record<string, string>;
    inventory: {
        status: string;
        before: string | null;
        after: string | null;
        metadata_changes: string[];
    }[];
    dependencies: ChangePair[];
    scope: {
        kind: string;
        id: string | null;
        before: string[];
        after: string[];
        origins: unknown[];
        [k: string]: unknown;
    };
    analysis_ids: (string | null)[];
    audit_id: string | null;
    measurement_deltas: Record<string, unknown>;
    measurements: Record<string, unknown>;
    workspace: Record<string, unknown>;
    outside_scope: Record<string, unknown>;
    entity_detail: {
        count: number;
        limitation?: string;
    };
    [k: string]: unknown;
};
export type EvidenceRow = {
    id: string;
    kind: string;
    context: string | null;
    owner: string | null;
    target: string | null;
    from_file: string | null;
    to_file: string | null;
    site: unknown;
    target_site: unknown;
    resolution: string;
    evidence?: {metadata?: Record<string,unknown>; references?: Record<string,{table:string; id:string}>; locations?: Record<string,unknown>};
    [k: string]: unknown;
};
export type EntityRow = {
    id: string;
    name: string | null;
    qualified?: string | null;
    kind: string;
    module: string | null;
    context: string | null;
    source: unknown;
    [k: string]: unknown;
};
type Entry = {
    bytes: number;
    sha256: string;
};
type Block = {
    first: string;
    last: string;
    path: string;
    count: number;
};
type Tables = Record<string, Block[]>;
type Descriptor = {
    snapshot_fingerprint: string;
    projection: Projection;
    analysis_id: string;
    audit_id: string | null;
    level: number;
    overview: string;
    tables: Tables;
};
type ComparisonDescriptor = {
    id: string;
    overview: string;
    tables: Tables;
};
type Catalog = {
    schema: 3;
    page_size: number;
    observations: Partial<Record<Side, Descriptor>>;
    comparisons: ComparisonDescriptor[];
    entries: Record<string, Entry>;
};
type Row<T> = {
    key: string;
    value: T;
};
export interface Reader {
    read(path: string, maxBytes: number): Promise<ArrayBuffer>;
}
export function invariant(value: unknown, reason: string): asserts value { if (!value)
    throw new Error(reason); }
const hex = /^[0-9a-f]{64}$/;
const id = (v: unknown): v is string => typeof v === 'string' && hex.test(v);
const integer = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0;
const strings = (v: unknown): v is string[] => Array.isArray(v) && v.every(x => typeof x === 'string');
const unique = (v: string[]) => new Set(v).size === v.length;
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b); // Python serializes object keys in sorted order.
export const pairKey = (a: string, b: string) => `${a}:${b}`;
const safePath = (p: unknown): p is string => typeof p === 'string' && p.length <= 512 && p.split('/').every(x => /^[a-zA-Z0-9._-]+$/.test(x) && x !== '.' && x !== '..');
const MAX = 32 * 1024 * 1024, CACHE = 8 * 1024 * 1024;
function entry(e: Entry) { invariant(e && integer(e.bytes) && e.bytes <= MAX && id(e.sha256), 'Invalid or oversized export member'); }
async function sha(data: ArrayBuffer) { invariant(globalThis.crypto?.subtle, 'SHA-256 unavailable; use native Markdown instead'); return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)), x => x.toString(16).padStart(2, '0')).join(''); }
function parse<T>(bytes: ArrayBuffer): T { return JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)) as T; }
function projection(p: Projection, contexts: Set<string>) { invariant(p && ['combined', 'behaviour', 'structure', 'api'].includes(p.lens) && (p.contexts === null || (strings(p.contexts) && unique(p.contexts) && p.contexts.every(c => contexts.has(c)))) && (p.kinds === null || (p.lens === 'combined' && strings(p.kinds) && unique(p.kinds))), 'Invalid projection'); }
export function validateOverview(o: Overview, d: Pick<Descriptor, 'snapshot_fingerprint' | 'projection' | 'analysis_id' | 'audit_id' | 'level'>) {
    invariant(o.schema === 3 && o.snapshot_fingerprint === d.snapshot_fingerprint && same(o.projection, d.projection) && o.analysis_id === d.analysis_id && o.audit_id === d.audit_id && o.level === d.level, 'Observation association mismatch');
    invariant(id(o.snapshot_fingerprint) && id(o.analysis_id) && (o.audit_id === null || id(o.audit_id)), 'Invalid observation identifiers');
    invariant(Array.isArray(o.contexts) && o.contexts.every(c => id(c.id) && typeof c.label === 'string' && typeof c.producer === 'string' && Object.prototype.hasOwnProperty.call(o.producers, c.producer)) && unique(o.contexts.map(c => c.id)), 'Invalid contexts');
    const contexts = new Set(o.contexts.map(c => c.id));
    projection(o.projection, contexts);
    invariant(Array.isArray(o.files) && Array.isArray(o.pairs) && Array.isArray(o.levels) && Array.isArray(o.scopes), 'Missing architectural tables');
    const files = new Map<string, FileFact>();
    for (const f of o.files) {
        invariant(id(f.id) && !files.has(f.id) && typeof f.path === 'string' && typeof f.language === 'string' && ['active', 'inactive', 'referenced', 'isolated'].includes(f.status) && typeof f.isolated === 'boolean' && typeof f.available === 'boolean' && (f.sha256 === null || id(f.sha256)) && (f.lines === null || integer(f.lines)) && (f.bytes === null || integer(f.bytes)) && integer(f.relations) && integer(f.entities) && strings(f.active_contexts) && f.active_contexts.every(c => contexts.has(c) && (o.projection.contexts === null || o.projection.contexts.includes(c))) && f.roles && Object.values(f.roles).every(strings) && Array.isArray(f.modules) && f.modules.every(strings), 'Invalid file descriptor');
        invariant(f.note === null || (typeof f.note === 'string' && f.note.startsWith('files/') && f.note.endsWith('.md') && !f.note.split('/').some(x => x === '..' || x === '.') && !f.note.includes('\\')), 'Invalid note path');
        invariant(f.source === null || (safePath(f.source) && f.source.endsWith('/sources/' + f.id) && f.sha256 !== null && f.available), 'Invalid source locator');
        files.set(f.id, f);
    }
    const boundaryReports = o.boundary_resolution ?? {};
    for (const [name,r] of Object.entries(boundaryReports)) {
        invariant(!!name && integer(r.version) && r.version > 0 && strings(r.producers) && unique(r.producers) && r.producers.every(p => Object.hasOwn(o.producers,p)), 'Invalid boundary resolver');
        const c = r.coverage;
        invariant(c && [c.considered,c.contract,c.indirect,c.unresolved].every(n => integer(n) && n >= 0) && c.considered === c.contract+c.indirect+c.unresolved, 'Invalid boundary coverage');
    }
    const pairs = new Set<string>(), incident = new Set<string>();
    for (const p of o.pairs) {
        const key = pairKey(p.source, p.target);
        invariant(files.has(p.source) && files.has(p.target) && p.source !== p.target && !pairs.has(key) && integer(p.count) && p.count > 0 && strings(p.kinds) && p.kinds.length > 0 && strings(p.contexts) && p.contexts.every(c => contexts.has(c) && (o.projection.contexts === null || o.projection.contexts.includes(c))), 'Invalid directed pair');
        invariant(p.boundaries === undefined || (strings(p.boundaries) && unique(p.boundaries) && p.boundaries.every(k => p.kinds.includes(k) && Object.hasOwn(boundaryReports,k))), 'Invalid pair boundary evidence');
        pairs.add(key);
        incident.add(p.source);
        incident.add(p.target);
    }
    for (const f of files.values()) {
        const active = f.active_contexts.length > 0, has = incident.has(f.id);
        invariant(f.isolated === !has && f.status === (active ? (has ? 'active' : 'isolated') : (has ? 'referenced' : 'inactive')), 'Inconsistent file status');
    }
    invariant(integer(o.level) && o.level < o.levels.length, 'Invalid partition level');
    let prev: Community[] = [];
    const eligible = new Set(o.files.filter(f => f.status !== 'inactive').map(f => f.id));
    for (const [level, groups] of o.levels.entries()) {
        invariant(Array.isArray(groups), 'Invalid partition');
        const owners = new Map<string, string>(), ids = new Set<string>();
        for (const g of groups) {
            invariant(typeof g.id === 'string' && /^c-[0-9a-f]{64}$/.test(g.id) && !ids.has(g.id) && g.key === `${String(level).padStart(8, '0')}:${g.id}` && typeof g.label === 'string' && strings(g.members) && g.members.length > 0 && g.metrics && Object.values(g.metrics).every(v => v === null || typeof v === 'number' && Number.isFinite(v)), 'Invalid community');
            ids.add(g.id);
            for (const i of g.members) {
                invariant(eligible.has(i) && !owners.has(i), 'Invalid community membership');
                invariant(g.members.length === 1 || !files.get(i)!.isolated, 'Isolate merged into community');
                owners.set(i, g.id);
            }
        }
        invariant(owners.size === eligible.size, 'Incomplete partition');
        for (const g of prev)
            invariant(g.members.every(i => owners.get(i) === owners.get(g.members[0])), 'Nonnested partitions');
        prev = groups;
    }
    const scopeIds = new Set<string>();
    for (const s of o.scopes) {
        invariant(o.audit_id && ['seam', 'island'].includes(s.kind) && typeof s.id === 'string' && s.key === s.kind + ':' + s.id && !scopeIds.has(s.key) && strings(s.members) && unique(s.members) && s.members.every(i => files.has(i)) && typeof s.label === 'string', 'Invalid audit scope');
        scopeIds.add(s.key);
    }
    invariant(o.coverage && strings(o.coverage.limitations), 'Missing coverage limitations');
}
export function validateComparison(c: Comparison, before: Observation, after: Observation, expected: string) {
    const b = before.facts, a = after.facts;
    invariant(c.comparison_id === expected && id(expected) && c.before_snapshot === b.snapshot_fingerprint && c.after_snapshot === a.snapshot_fingerprint && same(c.compared_projection, [b.projection, a.projection]), 'Historical association mismatch');
    invariant(c.compatibility && !['incompatible', 'not-comparable'].includes(c.compatibility.status) && strings(c.compatibility.limitations), 'Incompatible historical observation');
    const bf = before.files, af = after.files;
    const mapped = new Set<string>();
    for (const [i, j] of Object.entries(c.file_correspondence)) {
        invariant(bf.has(i) && af.has(j) && !mapped.has(j), 'Invalid correspondence');
        mapped.add(j);
    }
    const bi = new Set<string>(), ai = new Set<string>();
    for (const r of c.inventory) {
        invariant((r.before || r.after) && (!r.before || bf.has(r.before) && !bi.has(r.before)) && (!r.after || af.has(r.after) && !ai.has(r.after)) && (!r.before || !r.after || c.file_correspondence[r.before] === r.after), 'Invalid historical inventory');
        if (r.before)
            bi.add(r.before);
        if (r.after)
            ai.add(r.after);
    }
    invariant(bi.size === bf.size && ai.size === af.size, 'Incomplete historical inventory');
    invariant(c.scope && strings(c.scope.before) && strings(c.scope.after) && unique(c.scope.before) && unique(c.scope.after) && c.scope.before.every(i => bf.has(i)) && c.scope.after.every(i => af.has(i)), 'Invalid comparison scope');
    const bp = before.pairs, ap = after.pairs;
    const bs = new Set<string>(), as = new Set<string>();
    for (const r of c.dependencies) {
        invariant(['retained', 'composition-changed', 'observed-addition', 'observed-removal', 'no-longer-observed'].includes(r.status), 'Unknown historical pair status');
        invariant(r.limitations === undefined || strings(r.limitations), 'Invalid historical pair limitations');
        invariant(r.status === 'retained' || r.status === 'composition-changed' ? r.before !== null && r.after !== null : r.status === 'observed-addition' ? r.before === null && r.after !== null : r.before !== null && r.after === null, 'Historical status contradicts pair observations');
        for (const [s, pairs, seen] of [[r.before, bp, bs], [r.after, ap, as]] as const)
            if (s !== null) {
                invariant(strings(s) && s.length === 2, 'Invalid historical pair reference');
                const k = pairKey(...s);
                invariant(pairs.has(k) && !seen.has(k), 'Historical pair differs from projection');
                seen.add(k);
            }
        if (r.before && r.after)
            invariant(r.before.every((i, n) => c.file_correspondence[i] === r.after![n]), 'Historical endpoints do not correspond');
    }
    if (c.scope.kind === 'workspace')
        invariant(bs.size === bp.size && as.size === ap.size && c.scope.before.length === bf.size && c.scope.after.length === af.size, 'Incomplete workspace comparison');
}
export class Observation {
    readonly files: Map<string, FileFact>;
    readonly pairs: Map<string, Pair>;
    readonly contexts: Map<string, Context>;
    readonly owners: Map<string, Community>[];
    readonly incoming = new Map<string, Pair[]>();
    readonly outgoing = new Map<string, Pair[]>();
    constructor(readonly store: ArtifactStore, readonly side: Side, readonly descriptor: Descriptor, readonly facts: Overview) { this.owners = facts.levels.map(groups => new Map(groups.flatMap(g => g.members.map(id => [id, g] as const)))); this.files = new Map(facts.files.map(f => [f.id, f])); this.pairs = new Map(facts.pairs.map(p => [pairKey(p.source, p.target), p])); this.contexts = new Map(facts.contexts.map(c => [c.id, c])); for (const p of facts.pairs) {
        const a = this.outgoing.get(p.source) ?? [];
        a.push(p);
        this.outgoing.set(p.source, a);
        const b = this.incoming.get(p.target) ?? [];
        b.push(p);
        this.incoming.set(p.target, b);
    } }
    record<T>(table: string, key: string) { return this.store.record<T>(this.descriptor.tables, table, key); }
    async page<T extends {
        id: string;
    }>(key: string, page: number, table: string): Promise<T[]> { invariant(integer(page) && page < 100000000, 'Invalid evidence page'); const ids = await this.record<string[]>('lookup', `${key}:${String(page).padStart(8, '0')}`); if (ids === undefined)
        return []; invariant(strings(ids) && ids.length <= this.store.pageSize && unique(ids) && ids.every(id), 'Invalid evidence index'); const rows: T[] = []; for (const i of ids) {
        const r = await this.record<T>(table, i);
        invariant(r?.id === i, 'Missing canonical record ' + i);
        rows.push(r);
    } return rows; }
    async source(file: FileFact) { invariant(file.source && file.sha256 && this.store.memberHash(file.source) === file.sha256, 'Captured source unavailable or hash mismatch'); return new TextDecoder().decode(await this.store.bytes(file.source)); }
}
export class ArtifactStore {
    private closed = false;
    private cache = new Map<string, {
        value: Row<unknown>[];
        bytes: number;
    }>();
    private weight = 0;
    private constructor(private reader: Reader, readonly generation: string, private catalog: Catalog) { }
    get pageSize() { return this.catalog.page_size; }
    get comparisonCount() { return this.catalog.comparisons.length; }
    memberHash(path: string) { return this.catalog.entries[path]?.sha256; }
    static async open(reader: Reader) {
        const m = parse<{
            schema: number;
            catalog: Entry;
        }>(await reader.read('manifest.json', 65536));
        invariant(m.schema === 3, 'Unsupported Observatory manifest; regenerate the vault');
        entry(m.catalog);
        const data = await reader.read('catalog.json', m.catalog.bytes);
        invariant(data.byteLength === m.catalog.bytes && await sha(data) === m.catalog.sha256, 'Catalog hash mismatch');
        const c = parse<Catalog>(data);
        invariant(c.schema === 3 && integer(c.page_size) && c.page_size > 0 && c.page_size <= 128 && c.observations?.after && Array.isArray(c.comparisons) && c.comparisons.length <= 2 && !!c.observations.before === !!c.comparisons.length, 'Invalid Observatory catalog');
        for (const [path, e] of Object.entries(c.entries)) {
            invariant(safePath(path), 'Unsafe artifact path');
            entry(e);
        }
        const check = (d: {
            overview: string;
            tables: Tables;
        }) => { invariant(Object.hasOwn(c.entries, d.overview), 'Missing overview'); for (const blocks of Object.values(d.tables)) {
            let last: string | undefined;
            invariant(Array.isArray(blocks), 'Invalid block directory');
            for (const b of blocks) {
                invariant(typeof b.first === 'string' && typeof b.last === 'string' && b.first <= b.last && (!last || last < b.first) && Object.hasOwn(c.entries, b.path) && integer(b.count) && b.count > 0 && b.count <= 256, 'Invalid block range');
                last = b.last;
            }
        } };
        for (const [side, d] of Object.entries(c.observations)) {
            invariant(side === 'before' || side === 'after', 'Unknown observation side');
            invariant(d.overview === `observations/${side}/overview.json`, 'Overview side mismatch');
            check(d);
            for (const [table, blocks] of Object.entries(d.tables))
                for (const b of blocks)
                    invariant(b.path.startsWith(`observations/${side}/records/${table}/`), 'Evidence side mismatch');
        }
        for (const [n, d] of c.comparisons.entries()) {
            const prefix = `comparisons/${n === 0 ? 'workspace' : 'scope'}/`;
            invariant(d.overview === prefix + 'overview.json', 'Comparison side mismatch');
            check(d);
            for (const blocks of Object.values(d.tables))
                for (const b of blocks)
                    invariant(b.path.startsWith(prefix), 'Comparison block mismatch');
        }
        return new ArtifactStore(reader, m.catalog.sha256, c);
    }
    async bytes(path: string) { invariant(!this.closed, 'Export closed'); invariant(safePath(path) && Object.hasOwn(this.catalog.entries, path), 'Unknown export member'); const e = this.catalog.entries[path], data = await this.reader.read(path, e.bytes); invariant(!this.closed, 'Export closed'); invariant(data.byteLength === e.bytes && await sha(data) === e.sha256, 'Artifact integrity mismatch: ' + path); invariant(!this.closed, 'Export closed'); return data; }
    async json<T>(path: string) { return parse<T>(await this.bytes(path)); }
    async observation(side: Side) { const d = this.catalog.observations[side]; if (!d)
        return undefined; const o = await this.json<Overview>(d.overview); validateOverview(o, d); for (const f of o.files)
        if (f.source)
            invariant(this.memberHash(f.source) === f.sha256, 'Source hash association mismatch'); return new Observation(this, side, d, o); }
    async comparison(index: number, b: Observation, a: Observation) { const d = this.catalog.comparisons[index]; invariant(d, 'Unknown comparison'); const c = await this.json<Comparison>(d.overview); validateComparison(c, b, a, d.id); return c; }
    comparisonRecord<T>(index: number, table: string, key: string) { return this.record<T>(this.catalog.comparisons[index].tables, table, key); }
    async record<T>(tables: Tables, table: string, key: string): Promise<T | undefined> {
        invariant(!this.closed, 'Export closed');
        const ranges = tables[table] ?? [];
        let l = 0, h = ranges.length;
        while (l < h) {
            const m = (l + h) >>> 1;
            if (ranges[m].last < key)
                l = m + 1;
            else
                h = m;
        }
        const b = ranges[l];
        if (!b || key < b.first)
            return undefined;
        let hit = this.cache.get(b.path);
        if (hit) {
            this.cache.delete(b.path);
            this.cache.set(b.path, hit);
        }
        else {
            const data = await this.bytes(b.path), rows = parse<Row<unknown>[]>(data);
            invariant(Array.isArray(rows) && rows.length === b.count && rows[0]?.key === b.first && rows.at(-1)?.key === b.last && rows.every((r, n) => typeof r.key === 'string' && Object.hasOwn(r, 'value') && (n === 0 || rows[n - 1].key < r.key)), 'Invalid evidence block');
            hit = { value: rows, bytes: data.byteLength };
            if (!this.closed && hit.bytes <= CACHE) {
                const old = this.cache.get(b.path);
                if (old)
                    this.weight -= old.bytes;
                this.cache.set(b.path, hit);
                this.weight += hit.bytes;
                while (this.weight > CACHE) {
                    const k = this.cache.keys().next().value!;
                    this.weight -= this.cache.get(k)!.bytes;
                    this.cache.delete(k);
                }
            }
        }
        return hit.value.find(r => r.key === key)?.value as T | undefined;
    }
    close() { this.closed = true; this.cache.clear(); this.weight = 0; }
}
