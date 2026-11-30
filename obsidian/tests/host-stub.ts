/** Minimal native lifecycle contract, not a substitute for desktop acceptance. */
export class ItemView {
    constructor(readonly leaf: unknown) {}
    async open() { await this.onOpen(); }
    async onOpen() {}
}
export class TFile {}
export class Notice {}
export function setIcon() {}
