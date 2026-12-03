/** Camera-space disclosure policy, independent of the renderer and Obsidian.
 * All distances are CSS pixels (not device pixels or world coordinates). */
export const MIN_CORE_PX = 3.6;
export const coreMinimum = (community: boolean, halo = false) => MIN_CORE_PX * (community ? 1.9 : halo ? .75 : 1);
const clamp = (n: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, n));
export const communityCap = (shortSide: number) => clamp(shortSide * .065, 18, 44);
export function coreRadiusPx(size: number, ppu: number, community: boolean, halo: boolean, shortSide: number) {
    const radius = Math.max(size * ppu, coreMinimum(community, halo));
    return community ? Math.min(radius, communityCap(shortSide)) : radius;
}
export type CommunityScreen = {
    key: string;
    parent: string | null;
    /** Uncapped core and member extent, projected in CSS pixels. */
    core: number;
    extent: number;
    onScreen: boolean;
};
/** Parents precede children. Only reachable automatic decisions are retained.
 * A compact cluster must open even if its members occupy little world space.
 * A broad cluster can open sooner, once its territory has room for structure.
 * Panning off screen alone does not close a previously open cluster. */
export function semanticCut(screens: readonly CommunityScreen[], previous: ReadonlySet<string>,
                            manual: ReadonlyMap<string, boolean>, shortSide: number): Set<string> {
    const coreThreshold = clamp(shortSide * .045, 12, 32);
    const extentThreshold = clamp(shortSide * .105, 35, 84);
    const open = new Set<string>(), next = new Set<string>();
    for (const c of screens) {
        if (c.parent !== null && !open.has(c.parent)) continue;
        const explicit = manual.get(c.key);
        if (explicit !== undefined) {
            if (explicit) open.add(c.key);
            continue;
        }
        const retained = previous.has(c.key);
        const scale = retained ? .65 : 1;
        if ((c.onScreen || retained) &&
            (c.core >= coreThreshold * scale || c.extent >= extentThreshold * scale)) {
            open.add(c.key);
            next.add(c.key);
        }
    }
    return next;
}
export const sameCut = (a: ReadonlySet<string>, b: ReadonlySet<string>) =>
    a.size === b.size && [...a].every(k => b.has(k));
