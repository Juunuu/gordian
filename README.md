# Gordian

**Cut through complexity.**

Gordian maps software architecture from portable, deterministic semantic evidence. Its architectural core is language-independent; independent Rust, ECMAScript and Python frontends capture Rust, JavaScript, TypeScript and Python. Explore how a codebase is connected, identify boundaries worth investigating, and understand what changes when you refactor.

It is built for developers working on complex systems and for coding agents that need useful architectural context without repeatedly reading an entire repository.

Gordian runs locally. No LLM, API key, hosted service, database or Obsidian plugin is required.

Mixed captures also resolve supported static integration contracts (P10): Tauri JavaScript-to-Rust command registrations and Python subprocess invocations of explicitly identified repository scripts. These appear in the same dependency graph, including evidence, historical comparisons and Observatory integration filtering. This is deliberately not runtime tracing; see [CONTRACT.md](CONTRACT.md) for supported forms and limitations.

> **Status:** Pre-release. The Rust frontend currently supports Linux x86-64, including WSL2. The ECMAScript frontend uses Node.js 22+ and the pinned TypeScript compiler without executing inspected projects. The Python frontend uses AST and pinned Jedi with a controlled static execution boundary. Other semantic producers can provide valid bundles. The CLI and artifact formats are still evolving.

## What can Gordian tell you?

- **Dependencies:** Which files depend on each other, in which direction, and through which observed semantic relationships?
- **Communities:** Which parts of a workspace are closely connected, even when they span conventional directory or crate boundaries?
- **Seams:** Where do those communities interact, and which files account for their connections?
- **Audit islands:** Which connected, bounded sets of files make practical units for architectural review?
- **Engineering context:** What should a developer or coding agent understand before changing a file, symbol or subsystem?
- **Architectural evolution:** How did dependencies, boundaries and scope measurements change between two captured revisions?

These are tools for investigation, not automatic architectural verdicts. Gordian reports observed evidence and its limitations rather than assigning arbitrary quality or risk scores.

## Getting started

### Installation

For JavaScript and TypeScript, install Python 3.11+, Node.js 22+, npm and optionally Git. No Rust toolchain is required:

```bash
git clone https://github.com/Juunuu/gordian.git
cd gordian
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt
npm ci --ignore-scripts --prefix frontends/ecmascript
```

For Python, use a trusted Python 3.11+ environment and install the frontend dependencies. No Node.js or Rust toolchain is needed:

```bash
python -m pip install -r requirements-analysis.txt
python -m pip install -r frontends/python/requirements.txt
```

The Rust frontend requires a Linux x86-64 environment, Bash, Python 3.11 or newer, rustup, a C toolchain, and access to the Cargo registry for initial builds. Git is used for optional repository provenance.

On Debian or Ubuntu (including WSL2), with rustup already installed:

```bash
sudo apt install -y build-essential pkg-config patch python3 python3-venv unzip git
git clone https://github.com/Juunuu/gordian.git
cd gordian

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt

bash build.sh
./gordian --help
```

The build script installs the pinned Rust toolchain and builds Gordian's semantic engine against the bundled rust-analyzer sources and patches. Build products remain in `.build/`. Set `GORDIAN_BUILD_JOBS` to change build concurrency (default: five).

NetworkX is the only third-party analytical-core dependency; Jedi and Parso are needed only for Python extraction. If you already have a captured bundle, you can skip the native build and use the Python CLI for analysis, context retrieval, comparison and export.

### 1. Capture a workspace

```bash
mkdir -p ~/maps

./gordian extract ~/dev/my-project \
  --frontend rust --output ~/maps/my-project \
  --trust-workspace

./gordian verify ~/maps/my-project
```

For JavaScript or TypeScript:

```bash
./gordian extract ~/dev/my-js-project \
  --frontend ecmascript --output ~/maps/my-js-project
./gordian verify ~/maps/my-js-project
```

For Python:

```bash
./gordian extract ~/dev/my-python-project --frontend python --output ~/maps/my-python-project
./gordian verify ~/maps/my-python-project
```

Select the frontend explicitly; three are installed in this repository. The ECMAScript frontend reads compiler configuration and source without running project scripts or installing project dependencies. Existing dependencies improve semantic coverage.

This creates a portable snapshot of the observed semantic contexts, semantic relationships, captured source and an Obsidian vault.

The output location must be new and outside the inspected workspace. The Rust frontend requires a valid Cargo lockfile. For a different producer use `--frontend NAME_OR_EXECUTABLE`; the core requires no Cargo workspace.

**Rust capture:** only capture code you trust. Cargo build scripts and procedural macros can execute code during extraction. The trust flag is explicit consent, not a sandbox.

### 2. Explore the architecture

```bash
./gordian analyse ~/maps/my-project --lens behaviour

./gordian export ~/maps/my-project \
  --analysis ~/maps/my-project/analysis-behaviour.json \
  --output ~/maps/my-project-architecture
```

Gordian identifies communities from the selected dependency graph and measures their internal connections and external boundaries.

Choose the lens that matches your investigation:

| Lens | Focus |
| --- | --- |
| Combined | All eligible resolved and contract relationships |
| Behaviour | Operational relationships, including statically observed calls and use |
| Structure | Type, data, member, inheritance and contract relationships |
| API | Explicit interface, module, import, export and inclusion relationships |

Lenses can overlap. They describe selected static relationships, not runtime execution or public API visibility.

### 3. Visualise the workspace

Open the generated `~/maps/my-project-architecture` directory as a vault in [Obsidian](https://obsidian.md/).

The vault contains source notes, dependency links, captured code, community pages, descriptive measurements and graph filters. Community colours distinguish architectural groups; role and status tags help separate implementation, tests, inactive files and isolates.

- Use the **Graph view** to explore file dependencies.
- Open **Overview** to discover graph filters and navigation.
- Open **communities/Index** to inspect architectural groups and their boundaries.
- Use `path:communities/ -path:communities/Index.md` in the graph filter to see the community-level dependency graph.

The default vault from extraction works too, at `~/maps/my-project/vault`. The grouped export adds community analysis.

Obsidian is optional. The same evidence is available through Markdown, JSON and the CLI.

The optional [Gordian Observatory](obsidian/README.md) desktop plugin adds an interactive map with zoom from communities to files, evidence inspection and historical views. Add `--observatory` to `gordian export` or to `gordian compare` with `--vault` to include the portable graph and paged evidence alongside the Markdown vault. The plugin README covers build, installation and desktop acceptance.

### 4. Investigate architectural boundaries

```bash
./gordian audit ~/maps/my-project \
  --analysis ~/maps/my-project/analysis-behaviour.json \
  --max-lines 5000

./gordian audit ~/maps/my-project \
  --analysis ~/maps/my-project/analysis-behaviour.json \
  --seams
```

An audit island is a connected primary review scope selected against a captured source-line budget. Its surrounding dependencies are reported separately, so a bounded review does not hide the wider architecture.

Seams expose directional dependencies between communities. Use them to investigate concentrated coupling, cycles and subsystem boundaries before undertaking a redesign.

### Architectural locality (P13)

Community and audit-island measurements include directional boundary participation,
interior files, context-specific consumed and dependency entities (with targetless
record counts), and cumulative incoming/outgoing/combined file reach from zero
through three hops. Source lines count available captured files once; unavailable
files are reported separately. The observed interface is not the declared public
API, and graph reach is not required agent reading or predicted runtime impact.
These measurements are derived from the selected projection, not discovery weights.
Use the existing audit topology for actual file SCCs and quotient cycle components
(which are distinct). An Observatory export with an audit exposes both at the
selected level. Add `--change implementation|interface|contract` to a context
query for directional investigation candidates, including exact first-hop entity
consumers for symbol queries. Contract scenarios expand incoming file reach up
to three hops. No candidate is a claim that code must change.
Locality summaries participate in existing historical comparisons and bounded
community context. The Observatory exposes detailed locality in community and
island dashboards and scalar comparisons. Regenerate pre-P13 analyses and exports.

### 5. Retrieve engineering context

Instead of supplying a coding agent with an entire repository, retrieve a compact briefing about the part under investigation.

Replace the example path with a file in your workspace:

```bash
./gordian context ~/maps/my-project --file src/lib.rs

./gordian context ~/maps/my-project \
  --file src/lib.rs \
  --detail evidence \
  --max-bytes 4096
```

Queries can target files, symbols, file sets, communities, seams and audit islands. Briefings include relevant relationships, provenance and explicit omissions.

The default Markdown briefing is bounded to 2 KiB for a file or symbol, and 4 KiB for a file set or architectural scope. Source is excluded by default. Request JSON with `--format json`, captured source with `--include-source`, or complete evidence with `--detail complete --output evidence.json`.

Budgets are enforced against the actual serialized UTF-8 output, not estimated token counts. Gordian supplies evidence; the developer or agent decides what to do with it.

### 6. Compare architectural changes

Capture a baseline before a refactor and a second snapshot afterwards using equivalent extraction settings.

```bash
./gordian extract ~/dev/my-project \
  --frontend rust --output ~/maps/my-project-after \
  --trust-workspace

./gordian compare ~/maps/my-project ~/maps/my-project-after \
  --lens behaviour
```

Compare the whole workspace, a file or a previously discovered architectural scope. Gordian distinguishes retained, added and no-longer-observed relationships, reports configuration and coverage differences, and can compare fixed baseline membership with independently rediscovered scopes.

A comparison works from the saved bundles rather than the live repository. Incompatible observations are qualified or withheld rather than treated as equivalent.

## How it works

```mermaid
flowchart TD
    A[Workspace] --> B[Independent semantic frontend]
    B --> C[Normalized semantic observations]
    C --> D[Canonical snapshot and captured source]
    D --> E[Directed dependency projection]
    E --> F[Community analysis]
    F --> G[Seams and audit islands]
    D --> H[Engineering context]
    E --> H
    G --> H
    D --> I[Historical comparison]
    E --> J[Obsidian export]
    G --> J
```

The Rust frontend captures Cargo compilation units and resolves relationships through pinned rust-analyzer. The ECMAScript frontend uses the TypeScript Compiler API for configured and inferred JavaScript/TypeScript projects. The Python frontend combines AST operation discovery with Jedi declaration resolution. Each produces the same versioned [observation contract](CONTRACT.md) any other producer can supply. The core consumes only the bundle and derives graphs, communities, measurements and presentations from that evidence. Schema 3 replaces earlier snapshots; recapture maps and regenerate Observatory exports.

Community discovery uses a deterministic, weighted directed affinity model and recursive connected Louvain cuts. Semantic facets, bounded target diversity, degree normalisation, declared ownership and support roles influence affinity without altering observed dependencies. The authoritative graph retains direction and originating evidence. Community labels are derived from observed module and source vocabulary. Regenerate pre-P12 analysis, audit and vault artifacts from existing snapshots.

The snapshot is the semantic authority. Analysis, auditing, context retrieval, comparison and export do not require the original workspace or semantic engine.

## Design principles

- **Evidence over inference.** Preserve canonical identities and provenance. Disclose unresolved observations and unavailable source.
- **One source of truth.** Capture once, represent once, derive multiple views.
- **Local and independent.** No external analysis service, telemetry requirement or AI dependency.
- **Reproducible.** Pin semantic and analytical dependencies, retain observation context and verify saved artifacts.
- **Economical.** Keep ordinary queries bounded and avoid persistent caches, databases or background services.
- **Honest about uncertainty.** Missing edges are not proof of independence; static relationships do not prove runtime behaviour.

## Current limitations

Gordian ships Rust, ECMAScript and Python frontends. Rust native capture is supported on Linux x86-64 / WSL2 and defaults to workspace libraries and binaries; select packages, features and additional targets explicitly when needed. ECMAScript uses compiler configuration or disclosed NodeNext defaults, records missing resolution and distinguishes signature contracts from runtime targets. See [ECMAScript frontend](frontends/ecmascript/README.md). Python capture is static, with controlled imports and incomplete dynamic-language coverage. See [Python frontend](frontends/python/README.md) for its execution boundary, supported layouts and limitations. Automatic capture discovers supported project scopes and composes their observations into one verified workspace snapshot. Cross-language relationships are not inferred.

Some implicit operations, expanded references, block-local items and other static relationships are incompletely observed. Capture diagnostics and omitted compilation units qualify the results. Unsupported compiler configurations may prevent extraction.

Captured bundles can contain proprietary source and generated content. Keep them private unless you intend to share that material. Use `--offline` to prevent Cargo network access during capture when dependencies are already available.

## Documentation and development

- [Technical reference](REFERENCE.md) — command options, lenses, measurements, artifact formats, comparison semantics, trust boundaries and compatibility.
- [Engineering principles](AGENTS.md) — implementation and validation rules for contributors and coding agents.
- [Validation record](VALIDATION.md) — recorded test results and acceptance limitations.

Run the portable Python tests with `bash test.sh --python-only`. For native validation, use `bash build.sh --validate` followed by `bash test.sh`.

Gordian is in active development. The bundled extractor is built inside the pinned upstream workspace and is not yet a standalone crates.io package.

## Polyglot capture

```bash
./gordian extract ~/dev/project --output ~/maps/project \
  --frontend-option rust=--trust-workspace --frontend-option rust=--offline
```

Omit the Rust options for Python/ECMAScript projects. Rust remains opt-in for execution: a discovered Cargo project without explicit trust fails the capture rather than silently disappearing. A mixed-language capture routes producer options by name; for a single frontend the original direct options remain valid. Discovery captures independent nested Cargo workspaces as well as repository-wide ECMAScript and Python scopes. Cargo manifests that inherit workspace fields but have no available enclosing workspace (including excluded members) are not independent capture roots; explicitly declared missing workspaces still fail. Detached Rust source is therefore not semantically captured unless its owning workspace is available. The original `--frontend NAME_OR_EXECUTABLE` path remains available for targeted captures. For independently produced bundles with already aligned logical paths, use `./gordian compose rust:src-tauri=/path/to/rust ecmascript:.=/path/to/js --output /path/to/combined`. Capture names must be unique. Do not compose unrelated repositories or independently rooted bundles.

A new capture may be incompatible with observations produced by older frontend implementations. Capture both revisions with the same frontend versions and options for historical analysis. Polyglot capture does not install missing compilers, dependencies or semantic engines, or infer links across language boundaries.
