# Python semantic frontend

Install into a trusted Python 3.11+ environment (local acceptance used CPython 3.13.5). Jedi 0.20.0 and Parso 0.8.7 are the only new dependencies. After installation capture is offline and needs no Node.js or Rust tooling.

```bash
python -m pip install -r frontends/python/requirements.txt
python -m pip install -r requirements-analysis.txt
./gordian extract ~/dev/project --frontend python --output ~/maps/project
python -I frontends/python/extract.py ~/dev/project --output ~/maps/project-bundle
python -I frontends/python/extract.py ~/dev/project --dependency-path /path/to/dependency/sources --output ~/maps/project-with-deps
python -m unittest discover -s frontends/python/tests -v
```

Output must be fresh and outside the workspace. The independent producer emits a verified schema-3 bundle only. The integrated CLI derives its usual vault. Jedi is unnecessary for subsequent offline operations.

## Observation scope

AST supplies lexical ownership, declarations, syntax operations and locations. Jedi supplies static declaration destinations, including aliases, relative imports, re-exports and stub contracts. Observations include calls, constructor and method calls, attributes, callable references, decorators, inheritance, annotations, imports, re-export candidates, statically identified literal absolute dynamic imports and ordinary references. A unique declaration is not a guarantee of runtime dispatch. Ambiguous destinations are retained as typed alternative references; unknown callable destinations are indirect and failed static lookups unresolved. Forward-reference strings, protocols, dynamic attributes, descriptors, monkey patching, overloads and conditional runtime environments have incomplete coverage. Package-initializer re-export candidates are not proof of public API membership.

Discovery covers flat, src and namespace layouts, .py, .pyi and extensionless Python-shebang scripts. Statically readable project names and simple package-root mappings in pyproject.toml/setup.cfg are considered; executable packaging and arbitrary backend configuration are not evaluated. Dependency search uses trusted interpreter installation paths and explicit static dependency directories; no project dependency installation or virtual environment activation. Excluded build, vendor, virtual environment and cache directories are not workspace inventory. Non-workspace references remain external. Missing dependency resolution is visible, not guessed.

The context records interpreter, engine, logical roots and effective search configuration; source/configuration hashes are provenance, not context identities. Capture preserves UTF-8 bytes, BOM and line endings. Nonrepresentable encodings are unavailable; unparseable UTF-8 sources retain their captured bytes but are omitted from active semantic extraction. AST byte and Jedi character positions are mapped through per-source indexes. Workspace state is checked before publication and the canonical verifier checks source hashes. External dependency content is not comprehensively captured or stability-verified; concurrent transient changes between checks are not excluded.

## Execution boundary

Use a trusted installed interpreter, trusted Gordian checkout and trusted engine installation. The launcher runs a finite worker using that interpreter with isolated mode, site initialization disabled and bytecode writes disabled (-I -S -B). The worker explicitly loads the installed engine and Gordian modules. It does not select or run a workspace interpreter, execute project configuration, import project modules, process project .pth/startup hooks or load project extensions.

Jedi uses one explicit interpreter environment and project with static search roots. Automatic imports and unsafe extensions are disabled. Pinned Jedi internal hooks restrict compiled access to already-loaded interpreter builtins, discard inferred sys.path mutations and restrict module discovery paths. An audit hook provides additional protection against file-based non-engine code execution, native imports and child process creation. Temporary engine caches are removed with the extraction process; no persistent cache is introduced.

This is not an OS sandbox. Initial caller interpreter startup, the trusted installation, Python/Jedi/Parso internals and OS are outside the inspected-project boundary. Do not run Gordian with an untrusted project interpreter or environment. Parser/engine exploits and resource exhaustion are not sandboxed. Jedi internals are version-sensitive; re-run safety witnesses before changing either pin.

See [validation results](../../VALIDATION.md) for executed and outstanding checks.
