# Gordian P3.1 — review record

Input: `Gordian-P3-review(1).zip`, SHA-256 `35f28823acdfa76e24372c47477d2027eab5b109fad71fe0766f3079908de807`. Source distribution, not a Git checkout. P3.1 changes retrieval/presentation policy, not semantic extraction, graph projection, partitioning or island selection. Snapshot/dependency graph schema 2 and analysis schema 3 are unchanged. Audit schema advances from 2 to 3 because deterministic labels and tags change; old audit artifacts require regeneration, not source extraction or analysis regeneration. Canonical island IDs remain membership-derived.

## Implemented

- One context engine with disjoint workspace/internal/external/sysroot/other categories. Default ordinary retrieval presents workspace evidence and summarises other categories; exact symbols and targeted filters retain matching evidence. Explicit `--evidence-scope` and complete output provide stateless retrieval without hidden semantic deletion.
- Primary files/origins before boundaries; discovery-supported pairs before additional Combined pairs. Alternate boundary directions, then internal pairs; interleave detailed groups by pair within the same evidence tier. No learned or weighted relevance score. Compact Markdown, path aliases and structured JSON share the same evidence inventory and exact serialization budget.
- Distinguish policy-deferred detail, aggregate-only records, detailed records, explicit pair/member coverage and budget omissions. Pair aggregates overlapping detailed groups are counted once. Source remains opt-in, mandatory primary ranges cannot be truncated. Complete evidence is unbounded only with explicit output, and includes island origins/candidates.
- Seed-aware island labels; representative member path for duplicate seedless labels. Non-exclusive semantic package/module composition for communities/seams/islands and community vault notes. Source/quotient links remain outgoing-only; compact evidence text is shared with the existing vault renderer.
- No additional third-party runtime dependency, persistent index, database, daemon or tokenizer. No canonical schema change or semantic parser. Existing snapshot verification and global ID-prefix uniqueness checks retained; no speculative startup optimisation.

## Final executed validation

| Check | Result |
|---|---|
| `bash test.sh --python-only` | PASS — 47 tests (42 retained, 5 new), 22.920 seconds |
| Python compilation of owned modules, CLI and new fixtures | PASS |
| New mixed-evidence oracles | PASS — workspace-first ordering, discovery-first groups, exact category filters, exact symbol scope, complete record preservation, non-overlapping aggregate/detail counts, hard UTF-8 ceilings, primary island membership, seed labels, audit schema rejection and non-exclusive composition |
| Existing vault witness | PASS — compact `call(2) L1,2` replaces verbose `origin lines:1,2`; retained exact occurrence/location, canonical identity, source and directed graph assertions |
| Pinned upstream archive checksum | PASS |
| Canonical extractor, capture, graph, analysis, measurement and snapshot code comparison | PASS — unchanged bytes |
| Archive integrity, executable permissions, no caches/build products | PASS |
| Native extractor build, rustfmt/Clippy, live HIR, Bawi canonical bundle, native Obsidian | NOT RUN |

## Synthetic measurements

Retained `tests/benchmark_context.py`, 500 files, 10,400 records, 2,600 Behaviour directed file pairs. P3 and P3.1 ran from separate extracted distributions with the same fixture, projections and explicit API budgets. All byte measurements are actual UTF-8 output lengths. The P3.1 numbers below use the final renderer. File briefing and detailed rows preserve the same selected records; the seam also preserves all 20 records, with primary membership visible. Symbol briefing has different represented counts, so not an equivalent-detail byte comparison.

| Workload | P3 bytes | P3.1 bytes | Record coverage |
|---|---:|---:|---|
| File briefing, 4 KiB ceiling | 3,179 | 2,008 | 48/48 aggregate; P3.1 12/12 pairs |
| Combined detailed, 8 KiB ceiling | 7,337 | 5,270 | 48/48 detailed |
| Behaviour detailed, 8 KiB ceiling | 4,172 | 3,356 | 24/24 detailed |
| Source-inclusive Combined | 8,899 | 6,832 | 48/48 detailed; 80 source lines |
| Symbol briefing, 4 KiB ceiling | 4,017 | 4,048 | P3 20/48, P3.1 44/48 detailed |
| Seam briefing, 4 KiB ceiling | 4,011 | 3,188 | 20/20 aggregate; P3.1 10/10 primary members, 5/5 pairs |

Compact analysis JSON remains 1,497,865 bytes; compact audit JSON increases from 3,365,681 to 3,369,823 bytes due to descriptive labels/tags. Sample vault note header falls from 6,654 to 5,986 bytes. Median P3.1 retrieval after verified bundle loading: file briefing 73.3 ms, file evidence 84.5 ms, seam 104.8 ms. Fresh CLI median 966 ms, peak observed RSS 131,344 KiB. Baseline timings and final timings were collected with other local validation processes running; do not interpret these as controlled speedup evidence. No claim of reduced agent token usage.

`tests/benchmark_economy.py --baseline /path/to/P3/gordian` uses a distinct mixed fixture with 108 matching records: 5 workspace records (3 pairs), 100 sysroot references, 1 internal, 1 external, 1 other. It is not Bawi HIR evidence. P3.1 default detailed presentation defers non-workspace occurrences, retaining their category summaries. Exact symbol selection preserves 107 detailed records in both versions.

| Workload | P3 bytes | P3.1 bytes | Interpretation |
|---|---:|---:|---|
| Briefing, 2 KiB | 2,033 | 1,803 | P3.1 presents all 3 workspace pairs, aggregate coverage 108/108; P3 presented 105/108 |
| Briefing, 4 KiB | 2,418 | 1,803 | Both aggregate 108 records; P3.1 summarises sysroot |
| Detailed, 4 KiB | 3,762 | 2,257 | P3 detailed 108; P3.1 detailed 5, aggregate-only 103; not equivalent depth |
| Exact symbol, 16 KiB | 3,523 | 2,671 | Both detailed 107/107; no semantic deferral |

## Local acceptance

Activate the existing Python environment and run `bash test.sh --python-only`. Then reuse the existing P3 analysis and rebuild only the audit and vault:

```bash
chmod +x gordian rustc_capture.py build.sh test.sh
./gordian verify ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json
./gordian audit ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --max-lines 5000 --output ~/maps/bawi/audit-community-p31.json
./gordian export ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --audit ~/maps/bawi/audit-community-p31.json --output ~/maps/bawi-p31
./gordian context ~/maps/bawi --file crates/bawi/src/traffic/path/pacing.rs
./gordian context ~/maps/bawi --file crates/bawi/src/traffic/path/pacing.rs --detail evidence
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --lens behaviour --detail evidence
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --symbol TRAILER --detail evidence
./gordian context ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --audit ~/maps/bawi/audit-community-p31.json --seam bawi-bulk-bawi-mixed-modules
```

Use canonical island IDs from the new audit or its new tags; old island tags are not stable. Native compilation, rustfmt, Clippy, live HIR extraction, canonical Bawi evaluation and native Obsidian application tests: NOT RUN. The supplied archive contains no canonical Bawi snapshot and cargo is unavailable here. The source-role limitation (inline-test ownership absent from schema 2) remains. Very small budgets may still fail when mandatory provenance cannot fit; structured output is more verbose and deliberately has a larger default. Large scopes can still omit pairs or candidates; precise membership/origin recovery is available via complete artifact. Actual end-to-end agent cost remains unmeasured.

## Previous P3 validation (historical, not P3.1 results)

# Gordian P3 — review record

Input: `Gordian-P2-review(1).zip`, SHA-256 `00b47fcb53eb50a8ba515189af8d5c43e3451778ee2d0db96b8de61e14d751ae`. This is a source distribution, not a live Git checkout. Native extractor, Cargo capture, rustc wrapper, canonical snapshot normalization, pinned upstream archive, patches and lockfile are byte-identical to the supplied P2. Snapshot schema 2 and dependency graph schema 2 are retained; analysis schema 3 and audit schema 2 require regeneration.

## Implemented

- `evidence.py`: lazy in-memory references to canonical files, contexts, modules, entities, relationships, incident file/entity relationships, per-file coverage, captured bytes, byte/line spans, shared directed edge indexes. No persistent index. `graph.py` shares occurrence selection, workspace-edge eligibility and status rules with retrieval. `measure.py`, `analysis.py`, `naming.py`, `audit.py` and `vault.py` use the evidence layer where appropriate.
- `context.py`: one common resolved scope for files, file sets, exact entities, communities, seams and audit islands; default Combined evidence retains discovery contexts and explicitly distinguishes the discovery graph from evidence outside it. No NetworkX import for ordinary file/symbol retrieval. Explicit artifact validation reuses existing operations. Canonical IDs and unambiguous suffix/name selectors, targeted filters, grouped occurrences and complete canonical JSON export.
- UTF-8 budgets: default Markdown/JSON 4,096 bytes for briefing, 8,192 evidence, 16,384 source-inclusive; optional override. Whole entries are serialized and charged against metadata, separators, source, and final counters. Mandatory metadata and primary source fail rather than truncate. Only explicit `--detail complete --output FILE` is unbounded. Source excerpts are not reproduced by default; source ranges are merged and primary overlap removed when supporting source is requested.
- `roles.py`: captured Cargo target membership preferred, path-probable classification only when unavailable, unknown roles explicit; multiple roles allowed. Test-target membership and `cfg(test)` are not entity ownership or behavioural test coverage. The original extractor emits item-level `test_attribute` but canonical normalization did not retain it; P3 does not invent inline-test ownership or modify the canonical schema for this presentation feature.
- `vault.py`: outgoing-only semantic wikilinks, plain incoming and cross-lens references, outgoing-only quotient links, shared grouped-evidence renderer with a 4 KiB per-file evidence subsection, role and status tags, unassigned-test colours and graph filters. Preserved fenced source, navigation and membership. File-seeded island names expose their seed without changing membership identity. Native Obsidian graph behaviour not tested here; generated links are checked structurally.
- Derived scope summaries no longer repeat canonical relationship-ID lists across overlapping measurements; pair lists plus originating projection reconstruct them exactly. No changes to clustering, seam selection or snapshot facts.

## Executed validation

| Check | Result |
|---|---|
| `bash test.sh --python-only` | PASS — 42 tests (34 retained P0–P2, 8 new P3), final run 24.681 s |
| Python compilation of owned modules and CLI | PASS |
| P3 regression oracles | PASS — shared counts and measurement agreement; exact/qualified/ambiguous symbol and file selectors; file sets; architecture scope and artifact compatibility; inactive/referenced-only files; cross-lens context retention; complete canonical record equality; stateless filters; exact UTF-8 budget boundaries, tiny budgets, deterministic hash-seed and enumeration ordering; primary source and source span/CRLF, supporting overlap, mandatory budget failure; role classification and directional source/quotient links |
| Retained link oracles | PASS — changed expected reverse links to outgoing-only (intentional graph-fidelity correction); existing semantics, source preservation and evidence-reconstruction assertions retained |
| `upstream/SHA256SUMS` | PASS — bundled source archive matches its recorded SHA-256 |
| Extractor, capture, snapshot and upstream comparison | PASS — byte-identical to supplied P2 files |
| Rust build, rustfmt, Clippy, live HIR, native fixture tests | **NOT RUN** — cargo/rustup not installed in this environment |
| Bawi canonical bundle / pacing / payload / real seam / real test source | **NOT RUN** — only P2 source archive was supplied, no canonical Bawi snapshot; no semantic facts reconstructed from notes |
| Obsidian application testing | **NOT RUN** — graph filters/colour behaviour must be checked in the actual application |

Python checks exercise synthetic canonical records and existing replay-independent pipeline fixtures; they are not proof of native semantics, application compatibility, or runtime test coverage. Native smoke commands have been extended in `test.sh` but were not executed.

## Synthetic output and resource measurements

`python3 tests/benchmark_context.py` uses the retained P2 generator (500 files, 10,400 records, 2,600 Behaviour directed file pairs), no Cargo/HIR. P2 baseline regenerated from the supplied archive with identical generator, projection, partition parameters and 1,200-line island budget. Compact JSON serialization is UTF-8 without indentation. The retrieval timings are medians of three fresh transient evidence views with the already verified snapshot in memory, including snapshot fingerprint and actual serialization. Architectural scope timing also includes derived artifact fingerprints but not prior artifact verification. CLI timing includes process startup, complete bundle validation/source hashes and retrieval. All figures are single-environment synthetic observations, not Bawi performance claims.

| Output | P2 bytes | P3 bytes | Change |
|---|---:|---:|---:|
| Compact analysis JSON | 2,276,869 | 1,497,865 | -34.2% |
| Compact audit JSON | 5,309,024 | 3,365,681 | -36.6% |
| Behaviour file note incl. source | 8,272 | 8,119 | -1.8% |
| Behaviour file note header excluding source | 6,807 | 6,654 | -2.2% |

| P3 retrieval | Bytes | Matched | Represented | Omitted records | Source lines | Median ms |
|---|---:|---:|---:|---:|---:|---:|
| File briefing, Combined | 3,179 | 48 | 48 | 0 | 0 | 68.8 |
| File evidence, Combined | 7,337 | 48 | 48 | 0 | 0 | 74.7 |
| Equivalent Behaviour evidence | 4,172 | 24 | 24 | 0 | 0 | 75.0 |
| Source-inclusive Combined | 8,899 | 48 | 48 | 0 | 80 | 76.2 |
| Exact symbol briefing | 4,017 | 48 | 20 | 28 | 0 | 85.6 |
| Seam briefing | 4,011 | 20 | 20 | 0 | 0 | 116.3 |

The P2 Behaviour note header represented 24 selected records; P3 equivalent Behaviour evidence represents the same 24 records, with grouping, compact formatting and different navigation/provenance metadata: 6,807 -> 4,172 bytes (-38.7%). The Combined briefing is not an equivalent occurrence-detail comparison: it summarizes 48 records by pair, defers further locations, excludes source, and uses 3,179 bytes. Source inclusion adds 1,562 bytes to the Combined evidence output on this file, including source framing. The symbol briefing explicitly deferred 28 records; the seam briefing represented all 20 records but omitted 14 optional non-evidence rows. These measures separate aggregation, source exclusion and deferred evidence; they do not establish a reduction in total agent tokens.

Bundle validation/load 157 ms; fresh CLI median 957 ms, maximum process RSS 131,540 KiB over three invocations (Linux `/usr/bin/time`). CLI verification and snapshot fingerprinting are material costs; no daemon or cache added. The default file briefing's actual 3,179 bytes is within the 4 KiB hard limit; no tokenizer used. The exact symbol and seam results also remain within 4 KiB.

## Local acceptance and migration

```bash
cd Gordian
chmod +x gordian rustc_capture.py build.sh test.sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt
bash test.sh --python-only
python3 tests/benchmark_context.py
# Native acceptance (Linux x86-64 / WSL2, rustup and native build prerequisites)
bash build.sh
bash test.sh
# Reuse existing canonical Bawi bundle, no extraction required
./gordian verify ~/maps/bawi
./gordian analyse ~/maps/bawi --lens behaviour --output ~/maps/bawi/analysis-behaviour-p3.json
./gordian audit ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --output ~/maps/bawi/audit-community-p3.json
./gordian verify ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --audit ~/maps/bawi/audit-community-p3.json
./gordian export ~/maps/bawi --analysis ~/maps/bawi/analysis-behaviour-p3.json --audit ~/maps/bawi/audit-community-p3.json --output ~/maps/bawi-p3
./gordian context ~/maps/bawi --file crates/bawi/src/traffic/path/pacing.rs --analysis ~/maps/bawi/analysis-behaviour-p3.json
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --lens behaviour --detail evidence
./gordian context ~/maps/bawi --file crates/bawi-transfer/src/payload.rs --symbol TRAILER --detail evidence
```

Paths and symbols above are examples from the user's prior observations; if absent/ambiguous, use exact captured paths and IDs. Inspect `--help` for all selectors. For native Obsidian acceptance, open the new vault, inspect `path:files/`, enable arrows, test the source-role and status filters, verify that incoming and Combined-only references do not create source edges, and inspect the quotient graph filter. Check source bytes and compare detailed evidence and canonical complete results on pacing, payload, a real seam and an inactive/active test file.

## Remaining limitations / decisions

- Canonical schema 2 cannot identify item-level inline test ownership. Target classifications are file membership, not entity ownership; path classifications are explicitly probable. A future extraction decision is required if canonical test-attribute preservation becomes necessary.
- Context retrieval remains static and snapshot-bound. It does not establish runtime reachability, test adequacy or architecture quality. Huge mandatory metadata/primary source returns an explicit error, and an oversized grouped record may be omitted whole. Narrow by file, kind, symbol or evidence ID, or request complete evidence.
- Exact entity spans depend on what HIR captured. Expansion-only definitions with no literal source span are rejected for mandatory source retrieval. UTF-8 JSON source records reproduce bytes; Markdown fencing adds presentation framing.
- Audit-only artifact validation still regenerates the recorded analysis and verifies the audit, as P2 did. Passing analysis and audit together avoids Louvain rerun; validation remains computational work. Normal file/symbol queries without artifacts avoid community analysis entirely.
- No native extraction, Bawi snapshot evaluation or Obsidian runtime acceptance performed. P4/P5, historical comparisons, plugins and end-to-end agent token experiments remain outside this milestone.
