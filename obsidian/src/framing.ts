/** Distance-equivalent scale for a centred sphere in a real graph viewport.
 * Orthographic projection fits its diameter; perspective must fit its tangent
 * cone, including depth. All viewport measurements are CSS pixels. */
export function focusDistance(radius: number, width: number, height: number, halfFovTan: number, spatial: boolean): number {
    const w = Math.max(1, width), h = Math.max(1, height), short = Math.min(w, h);
    const padding = Math.min(40, short * .12);
    const slope = halfFovTan * (short - 2 * padding) / h;
    const r = Math.max(6, radius) * 1.05;
    return spatial ? Math.max(r + 1, r / Math.sin(Math.atan(slope))) : r / slope;
}
