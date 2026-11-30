/** Investigation references identify the request and its exact provenance. The
 * Gordian skill owns reusable procedure (verification, variable resolution, caveats). */
import type { Comparison, Overview, Projection, Side } from './artifacts';
export type Investigation = {
    kind: 'file' | 'files' | 'community' | 'seam' | 'island' | 'symbol' | 'pair' | 'evidence';
    id?: string;
    members: string[];
    level?: number;
    related?: string;
    evidence?: string;
    label: string;
};
export const quote = (s: string) => "'" + s.replace(/'/g, "'\\''") + "'";
function args(p: Projection, evidence = false) {
    const pre = evidence ? '--evidence-' : '--', out = [`${pre}lens ${quote(p.lens)}`];
    if (p.kinds) out.push(...p.kinds.map(k => `${pre}kind ${quote(k)}`));
    if (p.contexts) { if (p.contexts.length <= 8) out.push(...p.contexts.map(c => `${pre}context ${quote(c)}`)); else out.push(evidence ? '"${EVIDENCE_CONTEXT_ARGS[@]}"' : '"${CONTEXT_ARGS[@]}"'); }
    return out.join(' ');
}
const named = (k: string) => ['community', 'seam', 'island'].includes(k);
const view = (p: Projection) => `${p.lens}; kinds ${p.kinds?.join(', ') ?? 'lens default'}; contexts ${p.contexts === null ? 'all captured' : p.contexts.length <= 8 ? p.contexts.join(', ') : `${p.contexts.length} explicit (see overview)`}`;
const row = (k: string, v: string) => `${k.padEnd(10)}${v}`;
export function handoff(o: Overview, side: Side, generation: string, i: Investigation, comparison?: Comparison, overviewPath?: string) {
    const analytical = named(i.kind), scope = i.kind === 'symbol' ? `--symbol ${quote(i.id!)}` : analytical ? `--${i.kind} ${quote(i.id!)}` : i.members.map(f => `--file ${quote(f)}`).join(' ');
    const projection = o.projection, evidence = i.kind === 'pair' || i.kind === 'evidence';
    const cfg = analytical ? `--analysis "$ANALYSIS"${i.kind === 'community' ? ` --level ${i.level ?? o.level}` : ' --audit "$AUDIT"'}` : i.kind === 'evidence' ? '--lens combined' : args(projection);
    const command = `"$G" context "$S" ${cfg} ${scope}${i.related ? ` --related-file ${quote(i.related)}` : ''}${i.evidence ? ` --evidence-id ${quote(i.evidence)} --evidence-scope all` : ''}${evidence ? ` --detail evidence${i.evidence ? '' : ' ' + args(projection, true)}` : ''} --max-bytes ${i.kind === 'file' || i.kind === 'symbol' ? 2048 : 4096}`;
    return [
        `# Gordian investigation — ${i.label}`,
        'Reference only. Resolve with the Gordian skill against the verified snapshot.',
        '',
        row('snapshot', `${o.snapshot_fingerprint} (${side === 'before' ? 'baseline' : 'current'}; revision ${o.revision ?? 'not captured'})`),
        row('analysis', o.analysis_id + (analytical && i.kind !== 'community' ? `; audit ${o.audit_id ?? 'none'}` : '')),
        row('view', view(projection)),
        row('scope', `${i.kind} ${i.id ?? i.members.join(', ')}${i.level !== undefined ? ` (level ${i.level})` : ''}${i.related ? ` → ${i.related}` : ''}`),
        i.evidence ? row('record', i.evidence) : null,
        comparison ? row('history', `${comparison.comparison_id} (${comparison.compatibility.status})`) : null,
        row('catalog', `${generation}${overviewPath ? ` · ${overviewPath}` : ''}`),
        '',
        '```bash', command, '```',
        i.kind === 'pair' ? 'Related-file output may include the reverse direction; keep the selected endpoints.' : null,
    ].filter((x): x is string => x !== null).join('\n').trim();
}
export function comparisonHandoff(c: Comparison, generation: string) {
    const s = c.scope, kind = s.kind;
    const meta = c.scope_retrieval as { level?: number | null; rediscover?: boolean; requested_projection?: Projection; candidate_analysis_supplied?: boolean; baseline_audit_supplied?: boolean } | undefined;
    const base = c.analysis_ids[0] ? '--before-analysis "$BASELINE_ANALYSIS"' : args(meta?.requested_projection ?? (c.projection as Projection | undefined) ?? c.compared_projection[0]);
    const audit = c.audit_id && meta?.baseline_audit_supplied !== false ? ' --before-audit "$BASELINE_AUDIT"' : '';
    const candidate = c.analysis_ids[1] && meta?.candidate_analysis_supplied !== false ? ' --after-analysis "$CANDIDATE_ANALYSIS"' : '';
    const level = meta?.level ?? (c.community_evolution as { levels?: number[] } | null)?.levels?.[0];
    const selector = kind === 'workspace' ? '' : named(kind) ? ` --${kind} ${quote(s.id!)}` : s.before.map(i => ` --file ${quote(i)}`).join(' ');
    return [
        `# Gordian historical investigation — ${kind}${s.id ? ' ' + s.id : ''}`,
        'Reference only. Resolve with the Gordian skill; use the original baseline analysis/audit.',
        '',
        row('compare', c.comparison_id),
        row('baseline', c.before_snapshot),
        row('candidate', c.after_snapshot),
        row('scope', `${kind}; ${s.before.length} baseline → ${s.after.length} candidate files${level == null ? '' : `; level ${level}`}`),
        row('analysis', `${c.analysis_ids.map(x => x ?? 'none').join(' / ')}; audit ${c.audit_id ?? 'none'}`),
        row('status', `${c.compatibility.status}${c.compatibility.limitations.length ? '; ' + c.compatibility.limitations.join('; ') : ''}`),
        row('catalog', generation),
        '',
        '```bash',
        `"$G" compare "$BASELINE" "$CANDIDATE" ${base}${audit}${candidate}${level != null && c.analysis_ids[0] ? ` --level ${level}` : ''}${selector}${meta?.rediscover || c.evolving_islands ? ' --rediscover' : ''} --max-bytes 4096`,
        '```',
    ].join('\n');
}
