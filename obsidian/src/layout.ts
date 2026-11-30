import type { Overview } from './artifacts';
import type { LayoutInput, Positions } from './physics';
export function layoutInput(o: Overview, anchors: Positions = {}): LayoutInput {
    return {
        files: o.files.map(f => ({ id: f.id, halo: f.isolated, role: Object.keys(f.roles).sort().join('+') })),
        levels: o.levels.map(g => g.map(c => ({ id: c.id, members: c.members }))),
        pairs: o.pairs.map(({ source, target, count }) => ({ source, target, count })),
        anchors,
    };
}
declare const __LAYOUT_WORKER__: string;
/** The initial settle runs in a Worker embedded in the standalone bundle. No
 * filesystem/server lookup; closing or superseding terminates the actual job. */
export class LayoutJob {
    private worker: Worker | null = null;
    private cancel: ((reason: Error) => void) | null = null;
    run(input: LayoutInput): Promise<Positions> {
        this.stop();
        const url = URL.createObjectURL(new Blob([__LAYOUT_WORKER__], { type: 'text/javascript' }));
        try { this.worker = new Worker(url); } finally { URL.revokeObjectURL(url); }
        const w = this.worker!;
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => done(new Error('Spatial layout exceeded 60 seconds')), 60000);
            const done = (error: Error | null, value?: Positions) => {
                clearTimeout(timer); w.terminate();
                if (this.worker === w) { this.worker = null; this.cancel = null; }
                error ? reject(error) : resolve(value!);
            };
            this.cancel = err => done(err);
            w.onerror = e => done(new Error(e.message || 'Layout worker failed'));
            w.onmessage = e => {
                if (e.data.error) return done(new Error(e.data.error));
                const p = e.data.positions as Positions;
                if (!p || input.files.some(f => !Array.isArray(p[f.id]) || p[f.id].length !== 3 || !p[f.id].every(Number.isFinite))) return done(new Error('Invalid layout coordinates'));
                done(null, p);
            };
            try { w.postMessage(input); } catch (e) { done(e instanceof Error ? e : new Error(String(e))); }
        });
    }
    stop() { this.cancel?.(new Error('Layout cancelled')); this.worker?.terminate(); this.worker = null; this.cancel = null; }
}
