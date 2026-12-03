# ECMAScript semantic frontend

Uses TypeScript 5.9.3 (locked) and Node.js 22+ for both JavaScript and TypeScript. Python 3.11+ is required for the shared canonical validator/CLI. Rust, Cargo and rust-analyzer are not required.

From the Gordian root:

```sh
npm ci --ignore-scripts --prefix frontends/ecmascript
./gordian extract /absolute/project --frontend ecmascript --output /absolute/new-map
python frontends/ecmascript/extract.py /absolute/project --output /absolute/new-bundle
./gordian verify /absolute/new-bundle
npm test --prefix frontends/ecmascript
```

The independent executable produces only the schema-3 observation bundle and timing data. The integrated CLI verifies the same bundle and derives a vault. Choose fresh outputs outside the inspected project.

## Discovery and evidence

- JS/JSX/MJS/CJS and TS/TSX/MTS/CTS, including declaration sources.
- Standard tsconfig.json and jsconfig.json, compiler extends, project references (including nonstandard referenced config names), path aliases, package imports/exports, compiler module resolution and installed declaration dependencies. Each configured project is a distinct context; referenced projects are retained as context dependencies. Config exclusions remain separate from source inventory.
- Unconfigured package scopes use NodeNext module/resolution, ESNext, allowJs, checkJs disabled, JSX preserve, JSON module resolution and no emit. Package boundaries and module settings are recorded. A configured project governs its directory subtree, including excluded sources; no fallback program is invented for excluded files.
- Common dependency, vendor, cache and output directories are excluded from workspace implementation inventory; configured outDir/declarationDir are excluded too. Compiler-loaded dependency declarations may appear as referenced non-workspace sources. Non-ECMAScript assets and cross-language contracts are not projected as ECMAScript implementation.
- Compiler-backed invocation, constructor and member access, callable references, type references, inheritance/implements, module imports/re-exports, static dynamic imports, CommonJS require/import and general symbol references retain their native kinds and common facets. Signature and structural contracts are not asserted as concrete runtime dispatch. Ambiguous declarations retain alternate source locations; unresolved and indirect observations remain evidence, not graph edges.
- Source bytes and resolution inputs are checked for stability; UTF-16 compiler spans are converted to half-open UTF-8 byte ranges, including BOM and supplementary characters. Only the canonical verifier's accepted bundle is published. Producer version, compiler version, compatibility and configuration are recorded.

## Limitations and trust

No scripts, package application code, build, dependency installation, language service plugins or compiler emit run during capture. This is not a sandbox: the trusted compiler reads configured files and dependencies. Existing installed dependencies improve resolution; if absent, declarations, generated sources and nonstandard bundler loaders may be unavailable. No automatic build, bundler config execution or workspace mutation is attempted.

Static evidence does not prove runtime behaviour. Reflection, mutation, dynamic dispatch, nonliteral module names, implicit operations and JSDoc-only occurrences are incompletely observed. Non-UTF-8 or unreadable sources are unavailable. Only declaration roles are directly classified by this producer; the core may use disclosed path-based roles otherwise. Arbitrary standalone compiler config filenames are not auto-discovered unless referenced. Mixed-language workspace orchestration is outside P7.

Captured workspace source, semantic facts and diagnostics may be sensitive. Store bundles privately. The producer has no persistent cache, service or database.
