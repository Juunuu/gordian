import { compute, type LayoutInput } from './physics';
const ctx = self as unknown as { onmessage: (e: MessageEvent<LayoutInput>) => void; postMessage: (v: unknown) => void };
ctx.onmessage = e => { try { ctx.postMessage({ positions: compute(e.data) }); } catch (error) { ctx.postMessage({ error: String(error) }); } };
