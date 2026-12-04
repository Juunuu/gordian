import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';
const venvPython = fileURLToPath(new URL('../../.venv/bin/python', import.meta.url));
const python = process.env.PYTHON ?? (existsSync(venvPython) ? venvPython : 'python3');
const tmp = mkdtempSync(resolve('.test-'));
const fixture = mkdtempSync(join(tmpdir(), 'gordian-fixture-'));
const run = (cmd, args, env = process.env) => { const p = spawnSync(cmd, args, { stdio: 'inherit', env }); if (p.error)
    throw p.error; if (p.status !== 0)
    throw new Error(`${cmd} exited ${p.status}`); };
try {
    writeFileSync(join(tmp, 'package.json'), ' {"type":"commonjs"} ');
    const sources = ['src/artifacts.ts', 'src/atlas.ts', 'src/handoff.ts', 'src/layout.ts', 'src/physics.ts', 'src/metrics.ts', 'src/frame.ts', 'src/framing.ts', 'src/semantic-zoom.ts', 'src/labels.ts', 'src/d3-force-3d.d.ts'];
    run('tsc', ['--strict', '--target', 'ES2022', '--module', 'commonjs', '--moduleResolution', 'node', '--lib', 'ES2022,DOM', '--skipLibCheck', '--outDir', tmp, ...sources]);
    await build({ stdin: { contents: "export { ObservatoryView } from './src/observatory'; export { Scene } from './src/scene';", resolveDir: resolve('.'), loader: 'ts' }, outfile: join(tmp, 'view.cjs'), bundle: true, platform: 'node', format: 'cjs', target: 'node22', alias: { obsidian: resolve('tests/host-stub.ts') } });
    run(python, ['tests/fixture.py', fixture]);
    run(process.execPath, ['--test', 'tests/model.test.cjs'], { ...process.env, NODE_PATH: resolve('node_modules'), COMPILED: tmp, FIXTURE: fixture, LAYOUT: process.argv.includes('--layout') ? '1' : '0' });
}
finally {
    rmSync(tmp, { recursive: true, force: true });
    rmSync(fixture, { recursive: true, force: true });
}
