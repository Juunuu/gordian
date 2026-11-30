import { build, context } from 'esbuild';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
const worker = { entryPoints: ['src/layout.worker.ts'], bundle: true, platform: 'browser', format: 'iife', target: 'es2022', minify: true, write: false, legalComments: 'inline' };
const plugin = { entryPoints: ['src/main.ts'], bundle: true, platform: 'browser', format: 'cjs', target: 'es2022', external: ['obsidian', 'electron'], outfile: 'dist/main.js', minify: true, legalComments: 'inline', plugins: [{ name: 'embedded-layout', setup(b) { b.onLoad({ filter: /layout\.ts$/ }, async (args) => { const result = await build({ ...worker, metafile: true }); const text = await readFile(args.path, 'utf8'); return { contents: text.replace(/declare const __LAYOUT_WORKER__:\s*string;/, () => `const __LAYOUT_WORKER__:string=${JSON.stringify(result.outputFiles[0].text)};`), loader: 'ts', watchFiles: Object.keys(result.metafile.inputs).filter(x => !x.includes('node_modules')) }; }); } }] };
await mkdir('dist', { recursive: true });
for (const file of ['manifest.json', 'styles.css'])
    await writeFile('dist/' + file, await readFile(file));
if (process.argv.includes('--watch')) {
    const c = await context(plugin);
    await c.watch();
}
else
    await build(plugin);
