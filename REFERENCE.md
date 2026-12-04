# Gordian technical reference

For installation and a guided introduction, see [README.md](README.md). This reference retains detailed command semantics, artifact contracts, compatibility notes and engineering constraints.

Gordian is a deterministic, local-first architectural analysis core with independent semantic producers. Cargo observes Rust compilation units; pinned rust-analyzer HIR resolves Rust relationships. The pinned TypeScript Compiler API supplies ECMAScript observations; Python AST and pinned Jedi supply Python observations. Gordian preserves the evidence in a portable snapshot, projects relevant dependencies, and derives architectural communities, observed seams, bounded audit islands, compact engineering context, historical architectural comparisons and native Obsidian notes. No AI, network service, database or Obsidian plugin is required.

## Install (native extraction: Linux x86-64 / WSL)

Requirements: Bash, Python 3.11+ recommended (NetworkX 3.6.1 requires it), Git for optional provenance, rustup, C linker, patch, and access to Cargo registry dependencies for the bundled analyzer build. The pinned native toolchain is Rust 1.99.0, commit `b940084d7eb6a299eb4bfeb8e34901bc051e7ac4`. Upstream source, patches and the lockfile are bundled.

```bash
sudo apt install -y build-essential pkg-config patch python3 python3-venv unzip
cd Gordian
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt
bash build.sh --validate
bash test.sh
```

`build.sh` restores executable permissions automatically, including the Cargo wrapper. For a manually extracted ZIP or an offline-only installation, run `chmod +x gordian frontends/rust/rustc_capture.py build.sh test.sh` from the Gordian directory. Alternatively invoke `python3 gordian` or `bash test.sh` directly. Build products live in `.build/`. Set `GORDIAN_BUILD_JOBS` to control build concurrency (default five). NetworkX 3.6.1 is the **only** third-party analytical-core dependency. Python extraction separately requires Jedi and Parso. It is loaded for partitioning and audit topology/verification. Ordinary snapshots and structural analysis verification/export require neither NetworkX nor the semantic engine. Audit verification/export requires NetworkX, but never Cargo, rustup or HIR. For analysis-only installations skip `build.sh`; run `python gordian ...` directly, including on filesystems that do not preserve executable bits. `bash test.sh --python-only` runs the portable suite after the analysis dependency is installed.

For release validation, `bash build.sh --validate` checks formatting and strict Clippy on the extractor and on the five patched upstream packages: `base-db`, `hir`, `hir-def`, `ide` and `project-model`. Dependent upstream packages participate as dependencies. The release build uses the locked pinned workspace, compiles the extractor from the staged sources and installs the resulting executable. Run `bash test.sh` for the native semantic witnesses.

## ECMAScript extraction

Requires Node.js 22+, Python 3.11+ and the locked TypeScript compiler (5.9.3). Install with `npm ci --ignore-scripts --prefix frontends/ecmascript`. The same Python analysis environment is used by every frontend.

```bash
./gordian extract ~/dev/bookling --frontend ecmascript --output ~/maps/bookling
python frontends/ecmascript/extract.py ~/dev/bookling --output ~/maps/bookling-bundle
./gordian verify ~/maps/bookling-bundle
./gordian analyse ~/maps/bookling-bundle --lens behaviour
```

The independent executable emits a verified observation bundle without a vault; integrated extraction invokes that same executable and derives the default vault. See [frontend usage and coverage](frontends/ecmascript/README.md). Neither the schema nor the analytical pipeline requires ECMAScript-specific logic.

## Python extraction

Requires a trusted Python 3.11+ interpreter, Jedi 0.20.0 and Parso 0.8.7. Install using `python -m pip install -r frontends/python/requirements.txt`. No Rust, Node.js or network access is needed after installation.

```bash
./gordian extract ~/dev/gordian --frontend python --output ~/maps/gordian-python
python -I frontends/python/extract.py ~/dev/gordian --output ~/maps/gordian-python-bundle
./gordian verify ~/maps/gordian-python-bundle
```

The independent producer uses the shared canonical serializer and verifier. AST supplies operations and lexical ownership; Jedi supplies static declarations. Runtime dispatch, packaging and reflection are incomplete; ambiguity is preserved. Additional dependency source directories can be supplied with `--dependency-path` to the independent executable. No project code or environment startup hooks are intended to execute. The trusted analysis installation is not sandboxed. See [Python frontend](frontends/python/README.md) for the exact configuration, trust boundary and limits.

## Historical comparison

Compare two independently verified schema-3 snapshot bundles without reading the live checkout or invoking Cargo. Ordinary comparisons do not require NetworkX. Use equivalent extraction settings where practical, retain the original bundles, and keep each capture outside the source tree.

```bash
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --lens behaviour
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --file crates/bawi/src/traffic/path/pacing.rs
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --file crates/bawi/src/traffic/path/pacing.rs --detail evidence --max-bytes 8192
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --lens combined --detail complete --output ~/maps/bawi-comparison.json
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --lens behaviour --vault ~/maps/bawi-history
```

- The default briefing is Markdown, 2048 UTF-8 bytes for a single file and 4096 otherwise; evidence defaults to 8192 bytes. `--format json` uses the same budget and omission accounting. `--related-file PATH` narrows evidence mode. Use complete mode with a fresh output file for the unbounded structured comparison and canonical evidence references. Complete output does not embed source. A mandatory header that cannot fit causes an explicit error.
- `--file` is repeatable and selects **baseline** files. Fixed membership maps to corresponding candidate files; candidate-only files are visible in whole-workspace inventory, and `--related-file` can target them. Scope measurement is distinct from the complement and the entire workspace. Source sums are sums of captured bytes and lines; unavailable-file counts qualify those sums, and source deltas are withheld when unavailable members prevent comparison. Relative changes are ratios, not percentages; undefined denominators are null.
- Matching uses same logical paths first, then uniquely equal captured hashes among unmatched non-generated workspace files. A relocation candidate is not Git rename proof. Generated paths and external dependencies are not inferred relocations. Ambiguous matches are retained rather than guessed.
- Originating contexts are matched by exact canonical ID or unique equivalent target/package/root/configuration descriptors, ignoring dependency identity changes for that configuration comparison. Actual records are selected in corresponding contexts. Dependency changes and unmatched contexts are reported separately. Producer compatibility descriptors and context configuration govern semantic comparison; source inventories remain available when observations are incompatible. Capture compatibility means observed configuration, not proof of semantic completeness.
- Directed file-pair and per-kind/context/resolution compositions compare actual selected relationships, not raw occurrence ID equality. Span changes alone do not create pair changes. Coverage degradation, changed membership and uncertain endpoints qualify missing observations as no longer observed. Entity groups require unique captured file/module/name/kind correspondence in matched contexts; associated-item ownership and expansion continuity are not inferred. Equal counts are not equivalence.

### Fixed versus evolving investigations

```bash
./gordian compare ~/maps/bawi-before ~/maps/bawi-after \
  --before-analysis ~/maps/bawi-before/analysis-behaviour.json \
  --after-analysis ~/maps/bawi-after/analysis-behaviour.json
./gordian compare ~/maps/bawi-before ~/maps/bawi-after \
  --before-analysis ~/maps/bawi-before/analysis-behaviour.json \
  --before-audit ~/maps/bawi-before/audit-community.json --island ISLAND_ID
./gordian compare ~/maps/bawi-before ~/maps/bawi-after \
  --before-audit ~/maps/bawi-before/audit-file.json --island ISLAND_ID --rediscover \
  --detail complete --output ~/maps/island-comparison.json
```

`--community`, `--seam` and `--island` accept exact baseline IDs or unambiguous tags. `--level` selects the baseline partition level. Analysis/audit inputs are validated against their original snapshots. A baseline analysis owns the discovery lens and selection; do not mix it with manual projection options. When an audit contains a different measurement lens, its corresponding-context enrichment is reported separately, not used to replace discovery relationships. Fixed seam boundaries use the full baseline community sides; the seam's primary endpoint scope remains separately measured.

Supplying candidate analysis compares independent partitions only when configuration and mapped contexts agree. `--rediscover` can generate the candidate analysis with the original settings. Community and seam overlaps are descriptive many-to-many membership/edge transitions, not historical identities or proof of modularisation. Island rediscovery reuses the original policy and budget; file seeds require correspondence, community selection reports overlapping candidates, and a seam-seeded rerun requires uniquely corresponding complete sides. Missing seeds, excluded baseline contexts, degraded captures, or incompatible partitions can withhold rediscovery. Aggregate coverage or diagnostic changes qualify partition overlap. Candidate unresolved observations qualify a lost contribution in the same originating file, matched context and relationship kind. This records uncertainty about the observation. Unattributable diagnostics, omitted units and aggregate differences without supporting origins retain a global qualification.

### History vault and artifacts

`compare --vault DIRECTORY` creates a new native Obsidian vault for the candidate's actual common-context projection. Source notes carry `gordian/change/…` tags and plain-text historical changes. `History.md` and `comparison.json` contain the historical inventory; removed files do not become current graph nodes. No historical relationship becomes a wiki link. Use the ordinary `export` command for the full candidate projection or grouped analysis presentation.

Comparison schema **1** is derived. Each before/after field refers to the snapshot on that side. The fixed scope records the baseline partition level where relevant, its original membership and the mapped candidate membership. Evolution records independent partition or island memberships and their overlaps. Audit enrichment has its own measurement projection. Consumers can preserve these distinctions using the stored IDs, projections and measurements.

To bind inputs, check both snapshot fingerprints and the corresponding side of `compared_projection` before joining file pairs or evidence. A historical vault's `dependencies.json` records the candidate snapshot fingerprint and exact projected parameters. Ordinary graph exports and earlier historical graphs lack a fingerprint and can be verified against their bundle by regenerating the graph. Match each supplied analysis against its snapshot, projection and full `analysis_ids` digest. Match the audit against `audit_id`, its baseline analysis digest and its level. `comparison_id` is SHA-256 of compact, sorted-key canonical UTF-8 JSON for the comparison with that field removed. This digest binds the artifact's contents. Establish correctness by regenerating with the verified snapshots, analytical inputs and original flags. Preserve the invocation alongside the output when exact reproduction matters.

Retained pairs reference directed endpoints in each recorded projection. Changed pairs also carry originating evidence IDs. Their canonical records and source remain in the corresponding bundle. Analysis describes membership and quotient, audit describes seam and island membership, and the comparison's correspondence maps join historical observations without changing any canonical IDs. A consumer can read compact projections and derived measurements and request deeper evidence through the existing CLI. Complete artifacts still retain file and entity inventories, and Gordian's CLI comparison loads both canonical bundles.

Snapshot schema 3 replaces schema 2; recapture old maps. Graph and analysis algorithms remain unchanged, but derived artifacts must be regenerated from the new snapshot fingerprint. See `VALIDATION.md` for results and limits.


## Workflow

```bash
./gordian extract ~/dev/Bawi --frontend rust --output ~/maps/bawi --trust-workspace
./gordian verify ~/maps/bawi
./gordian contexts ~/maps/bawi
./gordian analyse ~/maps/bawi --lens combined
./gordian analyse ~/maps/bawi --lens behaviour
./gordian analyse ~/maps/bawi --lens structure
./gordian analyse ~/maps/bawi --lens api
./gordian export ~/maps/bawi \
  --analysis ~/maps/bawi/analysis-behaviour.json \
  --output ~/maps/bawi-behaviour
./gordian verify ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour.json
```

Extraction defaults to workspace libraries and binaries. Select packages with repeatable `--package NAME`, features with repeatable `--features NAME` (or comma-separated values), `--all-features`, or `--no-default-features`. `--tests` captures all Cargo targets, including tests and examples. `--offline` disallows Cargo network access. Input requires a valid lockfile; output must be fresh and outside the workspace. Each capture uses a fresh target directory.

`analyse` uses resolution `1.0`, seed `0` and writes `analysis-<lens>.json` into the bundle by default. For alternative configurations provide a fresh `--output` file. Use `--resolution 1.5` for a different clustering resolution, `--seed 42` for another reproducible run, and `--context FULL_ID` repeatedly to select origin contexts (IDs listed by `contexts`). Use repeatable `--kind NAME` instead of a named non-combined lens. `export` accepts the same projection filters without an analysis, or takes a recorded analysis; it cannot mix an analysis with different projection options. `--level 0` selects the finest discovered partition; the default is the broadest inferred system cut. Recursive local subdivision requires positive modularity gain and co-membership agreement under a second seed. Existing analysis files, vaults and captured sources are never overwritten.

```bash
./gordian analyse ~/maps/bawi --lens behaviour --context FULL_CONTEXT_ID \
  --resolution 1.4 --output ~/maps/bawi/behaviour-selected.json
./gordian export ~/maps/bawi --lens api --output ~/maps/bawi-api-only
./gordian export ~/maps/bawi --analysis ~/maps/bawi/analysis-structure.json \
  --level 0 --output ~/maps/bawi-structure-fine
```

Replace `FULL_CONTEXT_ID` with an actual ID. All post-extraction operations read only the saved bundle and derived input artifacts, never the original workspace or the semantic engine.

## Lenses and file eligibility

Lenses filter producer-supplied architectural facets. The table below describes the Rust frontend's current classifications, not a centrally maintained native-kind vocabulary. Other producers can supply new native kinds without modifying the core.

Lenses are predefined filters, not separate graph builders. Each individual resolved or contract relationship is filtered by its **originating** context and kind before file-pair aggregation. Destination membership is not an origin-context condition. Both endpoints must be workspace files (including workspace-owned generated files); self-file relationships, source-less endpoints, nonworkspace destinations and indirect/unresolved relationships remain in the snapshot but are excluded from this file graph.

| Lens | Snapshot relationship kinds |
|---|---|
| Combined | All kinds with resolved/contract evidence and eligible endpoints |
| Behaviour | `call` (including constructors), `method`, `operator_method`, `operator`, `function_item_value`, `field_reference`, `trait_contract`, `expands_macro` |
| Structure | `type`, `field_reference`, `implements`, `trait_contract` |
| API | `import`, `reexport`, `declares_module`, `includes_source` |

`reference` is intentionally combined-only: the snapshot does not classify all such references into more specific roles. Unresolved `operator` records never establish an edge. Macro expansion and source inclusion are compile-time relationships; behaviour and API are analytical lenses, not statements of runtime execution or public API visibility. Lenses overlap deliberately. A test compilation context contains ordinary code too. The snapshot does not preserve enough test ownership for a test-to-implementation coverage claim.

All workspace files stay in the projection. Status combines observed membership and incident projected edges:

- **Active:** membership in at least one selected context and a projected edge.
- **Isolated:** selected membership but zero projected degree; retained as a singleton.
- **Referenced:** projected endpoint without selected membership. This includes origin-only evidence; `referenced` (incoming) and `originating` (outgoing) flags distinguish the cases. These nodes are included in clustering without asserting active membership.
- **Inactive:** neither selected membership nor an incident projected edge. Retained in the vault but excluded from clustering. `isolated` is also an independent zero-degree flag, so inactive nodes have zero degree.

The default combined projection preserves P0's directed workspace edges and relationship evidence for legitimate snapshots. The change is filtering and explicit membership/status, not a new semantic engine. Verification now additionally checks origin/owner context, coverage/module context, and captured-source metadata. A malformed P0 bundle may therefore be rejected rather than silently accepted.

## Community analysis

The authoritative graph is directed, with exactly one edge per ordered file pair and all qualifying relationship IDs. P12 constructs a transient directed affinity graph over those same edges. Semantic facets weight distinct context-independent targets with bounded logarithmic diversity; contract interactions are discounted, as are connections to ubiquitous providers and broad orchestrators. Declared package ownership and support/production roles are soft factors. All edges remain positive. The versioned policy uses NetworkX 3.6.1 Louvain within each weakly connected component, splits disconnected candidate communities, requires local modularity gain of at least 0.025 over an intact parent and pairwise co-membership F1 of at least 0.65 under an adjacent seed. Connected children are recursively refined; fewer than four files cannot be subdivided by this policy. Levels are nested and stored fine-to-coarse. Singleton isolates are retained; an empty graph has one empty partition. Community IDs hash sorted membership independently of labels. Naming preserves informative observed prefixes and otherwise ranks distinct module, file and selected entity vocabulary; duplicate names receive a membership-path suffix. Affinity retention measures internal directed affinity divided by internal plus cut affinity, undefined without incident affinity. All original dependency metrics use the unweighted observed graph. The affinity, hierarchy and naming policies are part of the analysis configuration. Pre-P12 analyses and audits must be regenerated; existing canonical snapshots remain valid.

Measurements describe the **selected projection**, never architecture quality:

- Source lines: physical LF-delimited lines in captured available source, including blank/comment lines; a nonempty final unterminated line counts. Unavailable sources are counted separately and excluded from the line sum.
- Internal/incoming/outgoing: distinct directed file pairs; reciprocal relationships count twice. Distinct external files are the union of other projected files touching the community, not external crates excluded from the graph.
- Composition: selected relationship evidence counts by kind, separately for internal, incoming and outgoing edges. Repeated observations across contexts are not unique runtime operations.
- Cohesion: internal directed edge count divided by `n*(n-1)` for `n` member files, undefined (`null`) for singletons.
- Conductance: binary undirected cut edges divided by the smaller of the community volume and complement volume, where volume is the sum of undirected degrees. Undefined when the smaller volume is zero. The cut counts each unordered boundary pair once.
- Coverage: selected reference-observation counts, summed per community and by originating context; an empty report means no recorded observations, not proven complete coverage. Active membership and evidence-origin contexts are recorded separately.

The directed quotient contracts the selected partition, retaining directional boundary pair counts, kinds, contexts, evidence counts and the ordered `(source_file_id, target_file_id)` pairs. These resolve directly against `dependencies.json`, whose evidence IDs resolve into canonical snapshot relationships. No independently maintained quotient or graph cache exists. Missing edges are not proof of independence and high coupling is not inherently defective.

## Seams and audit islands

```bash
# Discover community scopes through Behaviour, measure the surrounding Combined boundary.
./gordian audit ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour.json --max-lines 5000
# An analysis is optional: defaults to Behaviour, resolution 1, seed 0.
./gordian audit ~/maps/bawi --seed-file crates/bawi/src/invitation/manager/pace.rs --max-lines 4000
./gordian audit ~/maps/bawi --analysis ~/maps/bawi/analysis-combined.json --seams
# Replace SEAM_ID_OR_TAG with a value printed by the previous command.
./gordian audit ~/maps/bawi --analysis ~/maps/bawi/analysis-combined.json --seam SEAM_ID_OR_TAG --max-lines 5000
./gordian verify ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour.json --audit ~/maps/bawi/audit-community.json
./gordian export ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour.json --audit ~/maps/bawi/audit-community.json --output ~/maps/bawi-audit
```

`--level` selects a partition; `--measure-lens` defaults to `combined`, accepts another named lens or `discovery` (exact discovery projection including custom kinds). Both use the same original context filter, including the distinction between all and explicitly selected contexts. Use `--sort` with `source_lines` (default for islands), `files`, `boundary_directed` (default for seams), `boundary_concentration`, `reciprocal_pairs`, or `cyclic_dependencies`; islands additionally support `internal_directed`, `distinct_external_files`, `cohesion`, and `conductance`. Sort descending, undefined last, then canonical ID. `--min-lines` filters small candidates while retaining unknown-sized and over-budget scopes; it also filters seam listings, without changing the underlying partition. `--output` selects a fresh artifact (default `audit-<method>.json`). If `--analysis` is omitted on audit verification/export, Gordian regenerates the recorded analysis from its configuration and checks its identity. Explicit analysis avoids reclustering.

A seam is one connected unordered pair of communities in the discovery partition, with both directed file-pair lists retained from the quotient. Its ID hashes the projection, level, partition memberships and pair of community IDs, never the labels. Seam measurements count participating files and their physical lines once. The unordered pair count collapses reverse edges; reciprocal pairs have both directions. Directional imbalance is `abs(A_to_B - B_to_A) / total directed seam edges`; concentration is the maximum number of directed seam edges incident on any one endpoint divided by total directed seam edges. Per-side concentrations use the same denominator. The optional secondary measurement examines edges between the **same** communities, even if their endpoints differ; it does not create or rename seams. A measurement lens may omit all edges of a discovery seam.

Topology records nontrivial directed SCCs and their complete internal edge evidence, cross-community SCC membership, directed in/out degrees, reciprocal pairs, active isolates, undirected articulation points and bridge edges. Quotient SCCs are recorded separately: contraction may produce a cycle that has no actual directed file cycle. No centrality calculation is imposed; these measurements do not prove defects, runtime contention, architectural quality or behavioural independence. All facts are relative to the discovery projection.

An island is a primary membership set (ID hashes sorted file IDs), separate from its surrounding boundary. The shared selector grows a connected binary neighbourhood by the greatest number of links to the selected set, then smaller captured line count, then canonical ID. Community mode uses whole connected communities that fit, otherwise existing finer levels, then bounded growth around uncovered members; disconnected groups are split into connected components without altering the partition. File mode retains the requested seed and reports omitted immediate frontier candidates, not an unbounded transitive closure. Seam mode grows only along observed seam edges, starting with a mandatory pair of endpoints; it repeatedly covers remaining seam pairs, preserving overlap and reporting omitted files and edges per candidate. It may produce multiple islands. Identical memberships are deduplicated, retaining discovery origins. No unrelated files are added to fill a budget.

Physical captured source lines are a proxy for review effort, not tokens. Each primary file is counted once. Optional unknown-sized or over-budget files are excluded and identified in omission details; mandatory seeds are never dropped, and their scope is marked `exceeded` or `unknown` if applicable. Boundaries never consume primary budget. Candidate omissions identify unavailable/oversized sources, those exceeding remaining budget, and other unselected files. Whole community scopes are measured with the same operation as arbitrary file sets. Scope concentration is max primary-file incident directed boundary count divided by total directed boundary edges. Incoming-only, outgoing-only and bidirectional external sets are disjoint; their union is the distinct external file set. External line counts separately count captured external files once. All metrics are descriptive; the default ordering is size, not quality or risk.

The audit artifact binds the snapshot fingerprint, full analysis identity, partition level, discovery/measurement projection, contexts, parameters, topology, seams, islands and directional dependency pairs. P3 removes repeated relationship-ID lists from derived measurement summaries: `file_edges` plus the originating projection reconstruct the exact canonical IDs via `graph.project` and `measure.evidence_ids`. Evidence counts and composition remain. Verification recomputes the artifact and rejects inconsistencies. Analysis schema is **3**, audit schema is **3**, and canonical snapshot and dependency graph schemas remain **2**. P12 retains the derived artifact schemas but changes the versioned discovery configuration. Regenerate older analysis and audit artifacts; no source recapture is needed. Island labels use actual discovery seeds or a membership-derived representative path to distinguish otherwise identical seedless labels; membership-derived IDs are unchanged.

## Engineering context

Ordinary file and symbol queries require only a verified schema-3 bundle. They do not run community detection, import NetworkX, read the live repository, or reproduce source by default. `--analysis` / `--audit` optionally enrich context with validated architectural membership. The originating discovery lens and context selection are preserved; evidence defaults to Combined with the same originating context filter. Evidence records can include same-file, external, unresolved and source-less observations excluded from the workspace graph. The output distinguishes records outside the discovery kind/context selection from records that do not form a discovery graph edge. Explicit `--evidence-context FULL_ID` replaces the originating filter; `--evidence-lens` and repeatable `--evidence-kind` select actual records, not intersections of aggregated edge metadata.

```bash
# Compact context (2 KiB Markdown file/symbol default, no source)
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --lens behaviour
# Exact symbol: ambiguous names are rejected; use the qualified name or canonical ID
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --symbol TRAILER
# Detailed evidence (4 KiB Markdown default); narrow by file/kind/category if needed
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --detail evidence --max-bytes 4096
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --evidence-kind reference --format json
# Explicitly request runtime mechanics or every matching category
./gordian context ~/maps/bawi --file crates/bawi/src/traffic/path/pacing.rs --detail evidence --evidence-scope runtime
./gordian context ~/maps/bawi --file crates/bawi/src/traffic/path/pacing.rs --detail evidence --evidence-scope all
# A selected file set
./gordian context ~/maps/bawi --file FILE_A --file FILE_B
# Architectural selections (replace tags with actual values from the generated artifacts)
./gordian context ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --community COMMUNITY_TAG
./gordian context ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --seam SEAM_TAG
./gordian context ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --audit ~/maps/bawi/audit-community-p31.json --island ISLAND_TAG
# Source is opt-in (16 KiB default); supporting spans are separately opt-in
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --include-source --detail evidence --max-bytes 16384 --output payload-context.md
# Unbounded canonical evidence is explicitly written to a fresh JSON artifact
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --detail complete --output payload-evidence.json
```

Files resolve by exact logical path, workspace-relative path, canonical ID or an unambiguous path suffix. Symbols resolve by name, producer-qualified name, full identity or unambiguous ID prefix (minimum 12 hex characters); multiple semantic entities may have the same name even in one file because compilation contexts differ. Use repeatable `--file` for sets, optionally constrained by `--symbol`. `--related-file`, `--evidence-kind` and `--evidence-id` filter matching evidence statelessly. `contexts` lists full context IDs. The detailed output groups same-origin-context, exact-entity-endpoint, resolution and projection-selection evidence by kind and observed locations; grouped line numbers are not unique semantic records. Each group carries an example canonical ID prefix; complete retrieval reproduces all matching canonical records including their full provenance. File and architectural briefings prioritise primary membership, original discovery pairs and additional Combined workspace pairs, alternating boundary directions before internal pairs within each tier. Detailed evidence retains exact context/resolution/endpoint groups and alternates file pairs before adding depth. Ordinary queries summarise internal, external, sysroot and other non-graph records; explicit `--evidence-scope workspace|internal|external|sysroot|other` filters the matching records, and `--evidence-scope all` requests all categories in detail. Exact symbols and explicit evidence filters retain directly selected records across categories. Complete retrieval defaults to all categories and respects explicit filters. `policy_deferred_records` distinguishes non-workspace detail deferred by default policy from budget omissions. `presented_records` is the union of distinct records represented by accepted aggregates and detailed groups; `aggregated_records` counts aggregate-only records, `detailed_records` counts occurrence-level records (grouped line locations can repeat), and `omitted_records` counts neither. Pair and member counters describe explicit inventory coverage; `omitted_by_type` identifies omitted entry categories. Category totals in headers are inventory, not occurrence evidence. Markdown uses compact path aliases defined in its header and example evidence IDs; JSON retains full provenance and structured endpoint fields. Symbol queries select only relationships with that exact owner or target; unknown ownership is never filled in by the containing file. Seams retrieve between the original two communities (including new Combined endpoints); their discovery membership and labels are not reinterpreted.

Markdown defaults: 2 KiB for file/symbol briefings, 4 KiB for architectural and file-set briefings or detailed evidence; JSON defaults to 8 KiB; explicit source inclusion defaults to 16 KiB. `--max-bytes` applies to the actual UTF-8 serialized Markdown or JSON response, including mandatory provenance, optional rows, source and final omission counters. No token estimator dependency is introduced. Complete entries are admitted deterministically; absent entries and underlying records are counted. Oversized mandatory metadata or primary source fails before writing stdout/output; use a narrower scope or larger budget. A group too large for the budget may be omitted as a whole; use the filters or complete evidence. `--detail complete` requires `--output`, is deliberately unbounded, always emits JSON, and cannot be combined with source inclusion or `--max-bytes`. All artifacts use exclusive creation; diagnostics go to stderr. `--include-source` reproduces the exact captured primary file or literal entity span, with source range metadata; JSON preserves exact UTF-8 source bytes. `--supporting-source` additionally selects available entity spans and bounded occurrence excerpts, merges adjacent/overlapping ranges, removes overlap with primary source, and reports budget omissions. It does not recursively expand dependencies. Unavailable primary source fails explicitly. Supporting spans with unavailable captured bytes are identified when available as notices. The source-line count measures reproduced line ranges, not model tokens.

Rust observations retain source roles and originating contexts rather than guessing inline-test entity ownership. Roles use captured workspace Cargo target membership when available, otherwise conservative `path-probable` classification (`tests/`, `examples/`, `benches/`, `build.rs`, `src/`) or `unknown`. A production library compiled as a test harness remains implementation-target membership; shared files may have multiple roles. The selected test-build flag, originating target role, unknown entity owner, and capture test-target request are distinct. Neither test-related roles nor static references establish behavioural coverage or sufficient tests.

### Upgrade to P6

Schema 3 is the only supported observation format. Recapture workspaces and regenerate analysis, audit and Observatory exports. See [CONTRACT.md](CONTRACT.md) for the canonical boundary.

## Obsidian

Open the extraction's `vault/` or a fresh grouped export as a vault. The source hierarchy is preserved in encoded paths under `files/`. Each note contains projection status, tags/properties, source checksum, outgoing file links, plain incoming dependency references, role/provenance tags, a byte-bounded shared grouped-evidence section, cross-lens summaries, captured byte-span source lines, actual captured symbol names and context descriptions, and fenced captured source. Only outgoing dependencies produce source-to-source links. Complete evidence remains in `dependencies.json` and the canonical snapshot. The exact bytes remain in the captured source bundle; notes display UTF-8 with replacement for invalid bytes.

Grouped export includes non-exclusive captured package/module composition (unknown membership is disclosed). It writes `communities/Index.md` and a page per community at the selected level, member links, descriptive metrics, directional community links and underlying boundary file links. Source notes have readable membership tags and separate canonical ID/label/tag properties; community pages link to files, not artificial source-to-source edges. Backlinks can provide community navigation.

Audit exports add `seams/Index.md`, `islands/Index.md`, individual pages, participation tags and links, omitted candidates, coverage limits, both projection descriptions and `audit.json`. Each page offers a source-graph filter. For an architecture-only graph use `path:communities/ -path:communities/Index.md`; only quotient relationships connect community nodes. Only outgoing semantic links form source-to-source and community-to-community edges. Incoming and cross-lens references are plain text; they do not create reverse wikilinks. Other navigation lives outside the primary source or quotient filters.

The generated `.obsidian/graph.json` sets `path:files/`, shows orphans, hides tags/unresolved nodes, and assigns deterministic community colours with separate unassigned-test and inactive/isolated colours. Role tags and status tags are independent; colour groups do not cluster files spatially. The Overview lists filter queries for implementation, tests, active membership, inactive files, isolated active files, communities, seams and islands. This keeps navigation pages outside the primary dependency graph. Colours are visual aids, not unique community identifiers. Obsidian's local graph and Backlinks may still show navigation notes. Native Obsidian application testing is not part of the Python validation; if an application version ignores saved settings, set the graph filter manually to `path:files/`.

## Output contract and ownership

```text
bundle/
  snapshot.json         # sole semantic authority, schema 3
  sources/<file-id>     # exact immutable captured bytes
  run.json              # extraction wall/RSS measurements, not semantic facts
  analysis-*.json       # optional reproducible partitions, measurements, quotient
  audit-*.json          # optional P3 artifacts, tied to snapshot and analysis
  vault/                # default combined projection; no NetworkX needed
    dependencies.json   # derived schema 2 graph + note paths
    coverage.json       # consolidated derived diagnostics and coverage
    Overview.md
    .obsidian/graph.json
    files/...
```

P1 moves the derived graph and coverage report into each vault, consolidating P0's separate diagnostics report into `coverage.json`. Export regenerates the same report/graph layout rather than maintaining extraction-only variants. Schema-3 snapshots with matching captured sources may be analysed directly; no reader for old derived graph or RustMap formats exists. The canonical source bundle is not changed by analysis or export. The analysis artifact records the canonical snapshot SHA-256 fingerprint, projection parameters, algorithm/dependency version, weighting, resolution, seed, levels, membership, measurements and quotient. `verify --analysis` and grouped export reject fingerprint/configuration mismatches, incomplete/noncanonical membership, inconsistent nested levels or measurements. This structural verification does not rerun Louvain or prove that an arbitrary partition is the one produced by the algorithm; rerun `analyse` for independent reproduction. `verify` checks the canonical IDs, referential integrity and source bytes; any available default P1 graph/coverage reports are checked against regeneration. Edited note contents are not verified by this command.

The code follows one spine:

```text
frontends/rust/capture.py / rustc_capture.py -> frontends/rust/extractor/src/main.rs (HIR)
     observed Cargo units         compact semantic facts
                       ->  snapshot.py   (normalize, validate, persist)
                       ->  evidence.py   (lazy canonical references, spans, coverage)
                       ->  graph.py      (one directed projection)
                       ->  analysis.py   (optional Louvain / quotient)
                       ->  measure.py    (common arbitrary scope metrics)
                       ->  naming.py     (evidence-backed labels and tags)
                       ->  audit.py      (seams, topology, scope selection)
                       ->  context.py    (scope retrieval, grouping, byte budgets)
                       ->  roles.py      (observed / probable path roles)
                       ->  vault.py      (one exporter, shared evidence rendering)
```

Python orchestration remains small and ordinary. No caches, database, background workers, generic framework, LLM integration or custom visual renderer. The embedded `gordian` Rust package builds inside the pinned upstream workspace; the distribution is not a standalone publishable crates.io package yet.

## Trust and semantic limits

`--trust-workspace` is required for Rust because Cargo build scripts and procedural macros execute code. This is not a sandbox. Only analyse trusted code/dependencies. The private compiler trace and explicit project JSON include compiler environment values and are not published. Crashes can leave private temporary capture directories. Captured source and generated content may be sensitive.

Native extraction is limited to Linux x86-64 and the exact selected features/packages/targets. Mixed host/target layouts, custom sysroots, unsupported compiler flags and indistinguishable normalized contexts remain unsupported. Metadata-only proc-macro units can be disclosed as omitted. The upstream sysroot model is approximate.

Static relationships do not prove runtime reachability or channel interactions. Some block-local items, implicit operations, globs and expanded non-call references are incompletely enumerated. `partial_static` indicates inherent coverage limitations; `degraded_static` additionally flags omissions, macro errors or parse diagnostics. No confidence/recall estimate is derived from diagnostics. Fingerprints include normalized snapshot facts and provenance; arbitrary build-script inputs, environment-only distinctions, concurrent edits that revert between checks, and portability across all machine paths remain limitations inherited from P0.

## Maintenance

Use `bash test.sh --python-only` for portable checks and `bash test.sh` for native fixtures plus structural repeat and all four lenses. `tests/replay_c1.py /path/to/unpacked-c1` replays archived compiler evidence only. Preserve independent semantic oracles and the pinned upstream source until a deliberate upgrade is justified. See `VALIDATION.md` for the actual review results and native acceptance procedure.
