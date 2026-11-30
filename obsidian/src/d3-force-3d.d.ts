// Minimal upstream API surface used by the layout model. d3-force-3d has no
// bundled TS declarations at the pinned version.
declare module 'd3-force-3d' {
    export interface SimNode {
        index?: number;
        x?: number;
        y?: number;
        z?: number;
        vx?: number;
        vy?: number;
        vz?: number;
        fx?: number | null;
        fy?: number | null;
        fz?: number | null;
    }
    export interface Link<N> {
        source: string | number | N;
        target: string | number | N;
    }
    export interface Force<N> {
        (alpha: number): void;
        initialize?: (nodes: N[], ...args: unknown[]) => void;
    }
    interface Simulation<N> {
        stop(): this;
        tick(iterations?: number): this;
        randomSource(f: () => number): this;
        force(name: string, f: Force<N>): this;
        alpha(): number;
        alpha(x: number): this;
        alphaMin(): number;
        alphaTarget(x: number): this;
        alphaDecay(x: number): this;
        velocityDecay(x: number): this;
    }
    interface Axis<N> extends Force<N> {
        strength(v: number | ((n: N) => number)): this;
    }
    interface Charge<N> extends Force<N> {
        strength(v: number | ((n: N) => number)): this;
        theta(v: number): this;
        distanceMax(v: number): this;
    }
    interface Collision<N> extends Force<N> {
        strength(v: number): this;
        iterations(v: number): this;
    }
    interface Links<N, L> extends Force<N> {
        id(f: (n: N) => string | number): this;
        distance(v: number | ((l: L) => number)): this;
        strength(v: number | ((l: L) => number)): this;
    }
    export function forceSimulation<N extends SimNode>(nodes: N[], dimensions?: number): Simulation<N>;
    export function forceManyBody<N>(): Charge<N>;
    export function forceCollide<N>(radius: number | ((n: N) => number)): Collision<N>;
    export function forceX<N>(x: number | ((n: N) => number)): Axis<N>;
    export function forceY<N>(y: number | ((n: N) => number)): Axis<N>;
    export function forceZ<N>(z: number | ((n: N) => number)): Axis<N>;
    export function forceLink<N, L extends Link<N>>(links: L[]): Links<N, L>;
}
