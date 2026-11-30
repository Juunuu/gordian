import { Plugin } from 'obsidian';
import { ObservatoryView, VIEW } from './observatory';
export default class GordianPlugin extends Plugin {
    async onload() {
        this.registerView(VIEW, leaf => new ObservatoryView(leaf));
        this.addRibbonIcon('orbit', 'Open Gordian Observatory', () => void this.open());
        this.addCommand({ id: 'open', name: 'Open Observatory', callback: () => void this.open() });
        const commands: [string, string, (v: ObservatoryView) => void][] = [
            ['fit', 'Fit the whole workspace', v => v.fitView()],
            ['search', 'Search the architecture', v => v.focusSearch()],
            ['copy', 'Copy agent investigation reference', v => v.copyInvestigation()],
            ['reload', 'Reload Observatory export', v => void v.reload()],
        ];
        for (const [id, name, run] of commands) this.addCommand({ id, name, checkCallback: checking => { const v = this.app.workspace.getActiveViewOfType(ObservatoryView); if (!v) return false; if (!checking) run(v); return true; } });
    }
    private async open() {
        const workspace = this.app.workspace;
        let leaf = workspace.getLeavesOfType(VIEW)[0];
        if (!leaf) { leaf = workspace.getLeaf('tab'); await leaf.setViewState({ type: VIEW, active: true }); }
        await workspace.revealLeaf(leaf);
    }
    onunload() { this.app.workspace.detachLeavesOfType(VIEW); }
}
