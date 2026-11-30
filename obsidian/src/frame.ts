/** One owner of pending display work, including invalidation during a frame. */
export class FrameLoop {
    private id: number | null = null;
    constructor(private draw: (now: number) => boolean,
        private schedule: (callback: FrameRequestCallback) => number = callback => requestAnimationFrame(callback),
        private unschedule: (id: number) => void = id => cancelAnimationFrame(id)) {}
    get pending() { return this.id !== null; }
    request() {
        if (this.id === null) this.id = this.schedule(this.run);
    }
    private run = (now: number) => {
        this.id = null;
        if (this.draw(now)) this.request();
    };
    cancel() {
        if (this.id !== null) this.unschedule(this.id);
        this.id = null;
    }
}
