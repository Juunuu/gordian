/** Small DOM helpers shared by the sidebar, toolbar and dashboards. */
import { setIcon } from 'obsidian';
export function el<K extends keyof HTMLElementTagNameMap>(parent: HTMLElement, tag: K, cls?: string, text?: string): HTMLElementTagNameMap[K] {
    const e = parent.ownerDocument.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    parent.appendChild(e);
    return e;
}
export function icon(parent: HTMLElement, name: string, cls = 'gd-icon') { const s = el(parent, 'span', cls); setIcon(s, name); s.setAttribute('aria-hidden', 'true'); return s; }
/** A button with an optional icon; `label` is always the accessible name and tooltip. */
export function button(parent: HTMLElement, opts: { label: string; icon?: string; text?: string | null; cls?: string; title?: string; action: (e: MouseEvent) => void }) {
    const b = el(parent, 'button', 'gd-button' + (opts.cls ? ' ' + opts.cls : ''));
    b.type = 'button';
    if (opts.icon) icon(b, opts.icon);
    const text = opts.text === undefined ? opts.label : opts.text;
    if (text) el(b, 'span', 'gd-button-text', text);
    b.setAttribute('aria-label', opts.label);
    if (!text || opts.title) b.title = opts.title ?? opts.label;
    b.addEventListener('click', e => { e.stopPropagation(); opts.action(e); });
    return b;
}
export function toggle(b: HTMLElement, on: boolean) { b.classList.toggle('is-active', on); b.setAttribute('aria-pressed', String(on)); }
export function check(parent: HTMLElement, label: string, checked: boolean, change: (v: boolean) => void, hint?: string) {
    const row = el(parent, 'label', 'gd-check');
    const box = el(row, 'input'); box.type = 'checkbox'; box.checked = checked;
    box.addEventListener('change', () => change(box.checked));
    const text = el(row, 'span', 'gd-check-text', label);
    if (hint) el(text, 'small', undefined, hint);
    return box;
}
/** Disclosure for optional technical detail. */
export function details(parent: HTMLElement, summary: string, open = false) {
    const d = el(parent, 'details', 'gd-details');
    el(d, 'summary', undefined, summary);
    d.open = open;
    return el(d, 'div', 'gd-details-body');
}
export const fmt = (n: number | null | undefined, digits = 0) => n === null || n === undefined || !Number.isFinite(n) ? '—' : digits ? n.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits }) : Math.round(n).toLocaleString();
export const pct = (n: number | null | undefined) => n === null || n === undefined ? '—' : `${(n * 100).toLocaleString(undefined, { maximumFractionDigits: n < .1 || (n > .99 && n < 1) ? 1 : 0 })}%`;
export function bytes(n: number | null) { if (n === null) return '—'; if (n < 1024) return `${n} B`; if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`; return `${(n / 1024 / 1024).toFixed(1)} MB`; }
export const plural = (n: number, one: string, many = one + 's') => `${n.toLocaleString()} ${n === 1 ? one : many}`;
/** Popover menu anchored to a toolbar button; closes on outside click or Escape. */
export function menu(anchor: HTMLElement, build: (body: HTMLElement) => void) {
    const doc = anchor.ownerDocument, host = anchor.closest('.gd-stage') as HTMLElement ?? anchor.parentElement!;
    host.querySelectorAll('.gd-menu').forEach(m => m.remove());
    const m = el(host, 'div', 'gd-menu');
    m.setAttribute('role', 'dialog');
    const a = anchor.getBoundingClientRect(), h = host.getBoundingClientRect();
    m.style.left = `${Math.max(8, Math.min(a.left - h.left, h.width - 320))}px`;
    m.style.top = `${a.bottom - h.top + 8}px`;
    build(m);
    const close = (e: Event) => { if (e instanceof KeyboardEvent ? e.key === 'Escape' : !m.contains(e.target as Node) && !anchor.contains(e.target as Node)) { m.remove(); doc.removeEventListener('pointerdown', close, true); doc.removeEventListener('keydown', close, true); if (e instanceof KeyboardEvent) { e.stopPropagation(); anchor.focus(); } } };
    doc.addEventListener('pointerdown', close, true);
    doc.addEventListener('keydown', close, true);
    (m.querySelector('input,button') as HTMLElement | null)?.focus();
    return m;
}
