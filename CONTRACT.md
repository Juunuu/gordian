# Gordian observation contract — schema 3

The observation bundle is the sole semantic authority. Producers discover and normalize semantic facts; the core validates, projects, analyses, compares and presents them. No core operation may depend on a producer implementation, compiler, source parser or live checkout.

## Invocation and ownership

A producer is an executable accepting an absolute workspace path and `--output PATH` for a new directory, followed by its own options. Exit nonzero on failure. The directory contains `snapshot.json`, `sources/<file-id>` for every available workspace source, and optionally `run.json` with noncanonical timing data. It does not contain an independently produced graph, vault or partition. Producer-specific options, environment configuration, input verification and trust gates are the producer's responsibility.

The core CLI selects an installed `frontends/<name>/extract.py` or a user-supplied executable with `--frontend`. Python executables are invoked with the CLI's Python interpreter. Without explicit selection the CLI discovers supported project scopes through trusted installed frontend discovery hooks. Each hook returns semantic roots and conservative input paths; it must not execute inspected workspace code. Capture runs the independent executables sequentially, with frontend-specific options routed by name. Nested semantic roots receive the common repository root through `--repository-root`. A discovery hook may also declare `SHARED_ROOT = True` to receive the common root for its root-level scopes when composing multiple captures. The CLI stages the result, verifies IDs, references and source bytes, derives the default vault, then publishes to a fresh location. Independently produced bundles can be used directly by all offline operations.

A trusted executable can execute arbitrary code; this boundary is not a sandbox. The Rust frontend additionally requires `--trust-workspace` because Cargo build scripts and procedural macros execute workspace code. No compiler environment or private trace is included.

## Encoding and identity

All canonical objects are JSON, UTF-8. Canonical serialization is Python `json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))`; equivalent implementations must produce the same UTF-8 bytes. Native identity descriptors should use strings, booleans, null, arrays, objects and integers rather than implementation-dependent floating-point representations. Hashes are lower-case hexadecimal SHA-256. An ID is the hash of the canonical descriptor without its `id`; file identity is the hash of the canonical logical path string. Exact IDs are observation identities, not guaranteed stable semantic identities across revisions.

File paths are forward-slash-separated logical paths, with no empty, dot or dot-dot components. A workspace-relative source uses `workspace/`; external and generated sources use collision-free producer-supplied logical paths. Physical absolute paths do not constitute workspace identity. Repeated observations of the same logical source must agree about its captured content. The frontend is responsible for deterministic identities, inventory and capture consistency.

Table enumeration order is immaterial to the snapshot fingerprint; other meaningful array orders remain meaningful. Producers should sort set-valued fields and tables. Raw source hashes are SHA-256 of the actual bytes, not of JSON representations.

## Snapshot envelope

Required keys:
- `schema: 3`
- `producers`: map from stable producer names to descriptors containing a `compatibility` object. This object contains the identity and observation rules needed to decide whether producer output is comparable. Other producer metadata may be preserved without core interpretation.
- `selection`: producer-supplied capture-selection descriptor; not interpreted as language syntax.
- `status`: `partial_static` or `degraded_static`.
- `limitations`: human-readable explanations. No absence of observations establishes independence or runtime equivalence.
- `coverage`, `diagnostics`: reported numeric measurements and diagnostics. Generic absence-related counters are described below.
- `omitted_units`: explicitly omitted observation scopes and reasons (producer-defined descriptors).
- `file_coverage`, `diagnostic_sites`: optional observations represented by arrays (empty when unavailable).
- `contexts`, `modules`, `files`, `entities`, `relationships`: canonical tables.
- Optional `provenance`: revision, source input hashes and other observation provenance.

The core does not normalize producer metadata into another semantic representation.

## Contexts

A context descriptor contains `producer` (key in producers), `root` (logical scope anchor, usually a source or project path), `package` (generic semantic grouping label, not a requirement for a package manager), `member` (whether this is a workspace context), `label` (human-readable name), `anchor` (producer-defined logical correspondence descriptor), `configuration` (producer-defined observation configuration), and `deps` (pairs of dependency labels and context IDs). Optional `version` and `metadata` preserve producer-specific facts.

The core matches a context using its producer, logical root (with uniquely established source relocation), anchor and configuration, and compares dependencies separately. Context identity includes the full descriptor. Different configuration is not equivalent observation. Ambiguous contexts are not guessed.

## Sources

A file descriptor contains `id`, `path`, `language` (display/code-fence name), `encoding: "utf-8"`, `scope` (workspace, external, runtime or other), `workspace` (true exactly for workspace scope), `generated`, `available`, `sha256`, `bytes`, `inventoried`, `active_contexts`, `referenced` and `roles`.

The content hash and byte length are mandatory for captured workspace files and null for uncaptured sources. The bundle stores source bytes only for available workspace files. Inventory, active context membership, reference incidence and isolation are independent properties. `roles` maps role names to explicit evidence-basis strings; optional `context_roles` maps active context IDs to role/basis maps, preserving context-specific roles. The core may use disclosed path heuristics when no role is known. A file's role is not evidence of an entity's ownership.

## Locations and entities

A literal location is `{"file": FILE_ID, "bytes": [START, END]}`; a null byte range is a file-level location. Ranges are half-open UTF-8 byte offsets. A derived location has `derived_bytes`, `origin` (nested location), `mapping` (nested literal/derived location or null), `attributed_file` (file ID or null), and `derivation` (producer description). Derived offsets are never interpreted as physical source offsets. Architectural attribution is literal file, explicit attributed file, or recursively the origin file. The mapped literal is used for source excerpts, not for silent re-attribution.

Modules are optional semantic grouping records with `context`, `path` (ordered display-name components) and `source` (location or null). The table can be empty. Entity descriptors contain `context`, `module` (nullable), `kind` (native), `name` (nullable), `qualified` (producer-provided name, nullable), and `source` (location or null). The core does not reconstruct language-specific names. Entities without modules are valid.

## Relationships

Each occurrence has `kind` (nonempty native name), `facets` (unique subset of behaviour, structure, api), `context`, `owner`, `target`, `site`, `target_site`, `from_file`, `to_file`, `resolution`, and `evidence`. Owner, target and context may be null. The direction is from dependent origin to destination. An owner can supply origin attribution when no occurrence location exists. A target entity supplies destination attribution; otherwise the target location supplies it.

Facets are producer observations under these shared definitions:
- **Behaviour**: static invocation, use of executable values, access or other operational associations.
- **Structure**: type, member, inheritance, data or implementation/contract associations.
- **API**: imports, exports, declarations, inclusion and other explicit interface/module-boundary associations.
- **Combined**: all eligible occurrences, including native kinds with no facet.

Facets may overlap. The native kind is retained; neither the core nor UI requires a central native-kind vocabulary.

Resolution is `resolved` (specific static target), `contract` (established contract, not necessarily runtime implementation), `indirect` (relationship but concrete target not established), or `unresolved` (resolution attempted and not established). Only resolved/contract records with distinct workspace source endpoints enter the directed file graph. The remainder remain available as evidence. Selection filters individual occurrences before aggregation.

Evidence is an object with optional maps: `metadata` (producer-native descriptive data), `references` (role to `{"table": "files|contexts|modules|entities", "id": ID}`), and `locations` (role to location). Semantic references and source ranges must use the typed maps, not opaque unvalidated IDs or paths in metadata. Cross-context and cross-producer targets are valid. The core verifies references and source attribution, not the truth of a producer's semantic claims.

## Coverage and historical comparison

Per-file coverage records identify `context`, `site`, optional `module`, and measured nonnegative integer counters. Common counters are `considered`, `unresolved`, `diagnostic_count`. Additional native counters may be reported; absent counters are unknown, not zero. Aggregated measurements sum reported values only. `diagnostic_sites` carry source locations, optional module and producer diagnostics. `coverage.resolution_unresolved` counts unresolved relationship records; `reference_sites_unresolved`, `origin_without_source` and `destination_without_source` may qualify comparisons where provided. Native diagnostics and omitted scopes remain visible.

Producer compatibility is checked independently of context identity. Context configuration changes, producer incompatibility, ambiguous correspondence, omitted scopes and degraded coverage qualify or exclude comparisons. Exact paths precede unique captured-content relocation candidates. Entity matching uses uniquely corresponding source/context/native kind and qualified name, not raw span offsets. Static absence is not runtime removal. No live source or producer invocation is necessary for comparison.

## Derived artifacts

The file graph, analytical partition, scope measures, audit islands, comparison, Markdown and Observatory package are derived from the verified snapshot. The Observatory package is version 3; regenerate it with the schema-3 core and matching plugin. No schema-2 compatibility loader exists. Old maps are retained on disk, but recapture is required to use P6. No independent second semantic model or producer-provided architectural conclusions are accepted.

## Composition

Independent single-producer bundles may be composed offline if they describe the same logical repository root. Composition verifies every input bundle, merges identical canonical IDs (source metadata must agree except for unioned membership, roles, inventory and incidence), copies captured sources once and verifies the result. It does not rebase or rehash entity identities, fabricate cross-language links, or merge derived graphs. Capture failures abort publication. For multiple capture scopes, `selection.captures` maps stable capture names to original selections, and each producer descriptor additionally contains `captures` with the original selection, status, limitations, coverage, diagnostics and omitted scopes. Aggregate numeric counters are capture totals except canonical resolution and reported workspace file counts, which are recomputed over unique records. Omitted scopes retain their capture name. Provenance input keys encode capture name and original input key; no external input completeness is implied. Single-root capture retains the original envelope. Automatic discovery checks source/configuration candidates and live captured workspace bytes across the session; transient changes, unobserved external inputs and producer-specific configuration limitations remain possible.

For composed snapshots, comparison uses per-producer capture reports to qualify changes attributable to that producer. Unscoped evidence or inconsistent aggregate unresolved totals still qualify changes globally. Whole-workspace community evolution remains conservative when coverage is degraded. Language filtering and colouring in the Observatory are display cuts over existing communities and edges, not semantic partitions.


## Boundary enrichment (P10)

The CLI resolves supported integration boundaries after ordinary composition and before publication, using only verified source bytes and canonical observations. Composition itself remains a pure merge; the offline compose command applies the same enrichment as automatic mixed capture. Original single-producer bundles remain valid and independently composable. No new graph or language-specific projection is introduced.

A producer may declare a versioned capability in its compatibility object, `boundary_facts` (map of mechanism name to positive integer). An original occurrence may retain a `boundary_candidate` object in evidence metadata: `mechanism`, `selector` (string or null), and `binding` (string or null). These describe an observed API/contract selector, not a resolved entity or physical path. The occurrence and any selector/binding source ranges use ordinary typed locations. A selector is never, by itself, sufficient evidence for a target.

A resolver emits ordinary canonical relationships. Their native kind is the mechanism name; metadata contains `boundary_resolver`, `selector` and `binding`. The origin context, owner, occurrence and file must correspond to an original candidate. Destination entities/locations and supporting registration/source locations use the ordinary typed evidence contract. The `destination_context_*` reference roles preserve destination semantic contexts even when a file-level contract spans multiple equivalent source definitions. A specific, established integration contract is `contract`; an unknown selector is `indirect`; a static selector without a unique evidenced destination is `unresolved`. Only contracts enter the existing file projection. Resolver reports are optional canonical `boundary_resolution` entries keyed by mechanism, each with positive integer `version`, sorted `producers` dependency names, and `coverage` counts (`considered`, `contract`, `indirect`, `unresolved`). Counts must agree with canonical records. The entire report participates in fingerprinting. Older bundles without candidate capability are not retroactively claimed to have complete boundary coverage; recapture those producers.

P10's deliberately narrow installed mechanisms:
- `tauri.command`: compiler-identified package invocations, exact unshadowed global API or parameter default binding; actual Rust Builder invoke_handler method plus semantically observed Tauri generate_handler macro and literal adjacent unparameterized command declaration; conventional nearest enclosing src-tauri application; direct same-module bare entries only. Duplicate physical definitions, aliases, qualified handler entries, renaming, dynamic registration and computed selectors are not guessed. Default bindings are conditional contracts, not claims about every injected runtime value.
- `process.script`: Jedi-identified Python standard subprocess API, literal Node/Python interpreter or sys.executable and exact captured script path anchored to the source location (or explicit anchored cwd), including a unique simple module-level anchor alias. Dynamic argv, shell execution, executable overrides, ambient cwd, PATH lookup and uncaptured targets do not establish a workspace edge.

Comparison qualifies changes when resolver identity or coverage, either dependent producer, or destination context correspondence changes. Display cuts may show only pairs containing boundary evidence; pair counts still include the complete selected canonical projection. The Observatory preserves aggregation and historical status; boundary reports and source links are generic presentation data, not a framework-specific UI engine.
