# P6 validation status

The P6 redesign is implemented on `dev/p6-language-independence`. The base revision is `d1eed8a0e15e711880f3891a5d3c1e995889ddbf`. Schema 3 intentionally replaces schema 2.

## Executed acceptance

| Gate | Result |
|---|---|
| Portable Python suite | PASS, 76/76, including the frontend-free pipeline and generic integrity/lens fixtures. |
| Observatory model suite | PASS, 16/16. |
| Full Observatory suite (including layout) | PASS, 18/18. |
| Observatory production build | PASS, TypeScript check and esbuild. |
| Native pinned Rust formatting, Clippy and release build | Started, result not yet established at handoff. |
| Live Rust witnesses and structural repeat | Pending native build. |
| Representative Bawi comparison and resource measurements | NOT RUN. Bawi is private and cross-repository access is not available to the branch runner. |
| Desktop Observatory acceptance | NOT RUN. |

The portable acceptance ran on `b8be05ba854aaab95183ae2182ed7be12a8c1e96` ([run 47020546000](https://github.com/Juunuu/gordian/actions/runs/47020546000)); the full Observatory and repeat Python acceptance ran on `4f8ea78c1bdbcd0ad714dd5c5bb496c325e7fb42` ([run 47021001294](https://github.com/Juunuu/gordian/actions/runs/47021001294)). The latter run also started native validation. No native equivalence or performance improvement is claimed without results.

The independent fixture uses two semantic producers, unfamiliar file formats and relationship kinds, module-free entities, and cross-producer relationships. The core is copied into a location without the Rust frontend, then verification, analysis, audit, context, comparison, export and independent executable dispatch are exercised. The Observatory loads the same neutral observations. These tests establish the architectural boundary, not accuracy of future language frontends.

Reproduce locally:
```sh
bash test.sh --python-only
(cd obsidian && npm ci && npm test && npm run build)
bash build.sh --validate
bash test.sh
```

The branch-only CI workflow used to execute these checks is temporary and is removed from the final tree. The historical results below refer to previous revisions, not P6.

---

# Gordian P4 final hardening

Checkpoint `1fee265d4c25419d5c5fce188e3df079e60fd226` on `p4-acceptance`. Integration baseline `7ef0d03`. New validation logs and regenerated artifacts are under `~/maps/gordian-p4-acceptance/hardening`. The original acceptance evidence and Bawi worktree were preserved.

## Final gates

| Gate | Result |
|---|---|
| Complete portable suite | PASS, 70 tests, including a new origin-coverage regression and assertions for scope-level and historical graph bindings. |
| Rust formatting and strict Clippy | PASS on `gordian`, `base-db`, `hir`, `hir-def`, `ide` and `project-model` with Rust 1.99.0. These are the owned extractor and all packages patched by Gordian. Clippy used `--locked --release --no-deps -- -D warnings`; no lint exceptions were added. Untouched dependencies were built as needed. |
| Fresh pinned release build | PASS. Upstream archive verified against `upstream/SHA256SUMS`; toolchain commit `b940084d7eb6a299eb4bfeb8e34901bc051e7ac4`; all five patches applied. Locked release compilation linked `gordian` in 52.48 s with existing dependency caches. |
| Native semantic validation | PASS on the newly installed engine. All four HIR witnesses, structural repeat, independent vault export, four lenses, audit and context workflows passed. The extended fixture's complete snapshot and dependency index matched byte-for-byte between the previous and final engines. |
| Independent Bawi regression | PASS, both retained canonical bundles verified and regenerated Behaviour and Combined comparisons, fixed and evolving scopes, and candidate vault passed the independent checker. |
| Dependency boundaries | PASS. Native extraction and verification ran in a clean venv without NetworkX. Historical workspace and file comparison ran there with a Python-only PATH. |
| Determinism and byte budgets | PASS. Complete Behaviour and evidence Markdown matched for hash seeds 1 and 317. Exact 2, 4 and 8 KiB ceilings, UTF-8, JSON, omitted counts and absent source payloads verified. A 32-byte budget failed explicitly with empty stdout. |
| Historical vault | PASS, 348 candidate notes and 1,381 directed pairs independently matched the projection, including actual outgoing note links. The exported candidate fingerprint and parameters matched the comparison. |
| Bawi recapture | NOT RUN. The native changes affect formatting and lookup-only collection implementation. The live old/new fixture comparison matched exactly, and the archived Bawi facts and fingerprints remain independently verified. |
| Native Obsidian visual rerun | NOT RUN. This revision adds machine-readable graph provenance and preserves the rendered notes and links. The prior Windows-local visual PASS is recorded below. |

All ten previously recorded Clippy diagnostics were in owned Rust. The extractor now uses rust-analyzer's existing locked Fx hash types for lookup-only tables, removes a needless borrow and combines two nested pattern checks. No iteration depends on the changed hash containers. Two formatting defects in upstream additions were corrected directly in `extractor/units.patch`. The broader formatting and lint gates passed on every patched package. No upstream revision or extraction rule changed.

The installed `.build/gordian-engine` and Cargo's new `.build/target/release/gordian` both hash to `3f114775844889c54509b4c2dcb2d4f91afd6a83790025ac9d7b4d9aa46b852a`, distinct from the prior `db6d4963f0178b9ceab9902c49d94b844f41720aa8600bd409bb501b45d34242`. The final lockfile hashes to `24a861f950a6498142445ff50edef31d55a180205e6fa845ded3f74a7d45804c`. The only dependency change is the owned crate's explicit use of the already locked `rustc-hash` 2.1.2. Input and executable hashes are in `hardening/provenance.sha256`; the toolchain and commands are in `rustc.txt` and `build.log`.

## Coverage and Bawi regression

Canonical unresolved relationships carry originating files, contexts and kinds on both Bawi sides. All changed unresolved buckets belong to the same workspace `bawi` library context. Four operator observations disappeared from `connection.rs`, three appeared in `peer_transport.rs`, and one appeared in `attempt_authority.rs`. One unresolved method appeared in `peer_transport.rs`. They are observations by bucket, without individual historical pairing or attribution to lost resolved calls. The definition diagnostic count changed 207 → 206 and the snapshots have no diagnostic sites for that change. The global qualification remains justified for this comparison.

When a candidate records an unresolved observation in the same origin file, corresponding context and kind as a lost resolved or contract contribution, that contribution receives an uncertainty flag. This also works with equal overall unresolved totals. Unscoped candidate observations, unexplained aggregate changes, global diagnostics and degraded captures retain a conservative global flag. Existing endpoint coverage and membership checks remain. No canonical schema change.

The independent checker preserved the two exact Bawi revisions listed in the previous record and verified their 72 exact contexts. It reproduced 346 → 348 files, 24 modifications, −95 lines, 1,372 → 1,381 Behaviour pairs and 2,468 → 2,478 Combined pairs. It reproduced the fixed community's −609 lines, −8 internal and +17 boundary pairs, the complement's +514 lines, 76 seam crossing pairs on each side, and the 1,497 → 1,589 line fixed island. The rediscovered island has eight files, 1,384 lines and five retained fixed members. Canonical evidence again traced two `generate_attempt_id` calls from `connection.rs` before and two from `attempt_authority.rs` after. The final workspace output has the checkpoint fingerprints and the same previous comparison facts, plus the explicit coverage-scope and partition-level fields.

## Memory, artifacts and context

Two decoded snapshots occupied about 445 MiB RSS before comparison. The snapshot JSON inputs were about 93 MiB each, and the JSON decoder plus the second decoded bundle set the new peak. Verification indexes and captured-source hashing were transient; source bytes were read one file at a time. In the baseline instrumented run, graph projections added about 1.8 MiB RSS, preparing the measurement evidence indexes about 14 MiB, pair and entity correspondence plus evidence grouping about 13 MiB, and candidate partitioning about 11 MiB. Serialization of the complete comparison added about 3 MiB RSS after the result was built. RSS differences are process phase samples, with allocator reuse between phases.

The old snapshot fingerprint allocated a full canonical JSON string and UTF-8 byte copy. Streaming its canonical rows into the same SHA-256 byte stream preserved both established snapshot fingerprints and removed that transient peak.

| Genuine Bawi CLI measurement | Checkpoint → hardened |
|---|---:|
| Behaviour complete wall time | 6.51 → 6.40 s |
| Behaviour complete peak RSS | 635,820 → 552,536 KiB (13.1% reduction) |
| Behaviour complete size | 2,916,669 → 2,916,713 bytes |
| Hardened Combined wall time / RSS / size | 6.63 s / 552,536 KiB / 3,458,049 bytes |

Measurements are local observations with some concurrent validation. The RSS difference has a phase-level explanation. Wall time does not establish a controlled speedup. Both snapshots still load as Python objects. The synthetic benchmark detected all 235 changed pairs and wrote 2,115,863 bytes complete, with 144,484 KiB process peak RSS and 0.749 s median fresh CLI. Its median load, comparison and JSON render times were 0.306, 0.459 and 0.0037 s.

The 4 KiB Behaviour briefings remain 4,057 Markdown bytes for 17 of 54 changed pairs and 3,907 JSON bytes for 10. At 2 KiB the sizes were 2,039 and 1,927 bytes; at 8 KiB they were 8,111 and 7,998 bytes. Targeted retrieval still returns both originating attempt-authority call groups. No renderer changes were needed.

Retained dependency rows still reference projected endpoint pairs. Changed rows reference canonical evidence by side. Complete output retains file and entity inventories for offline inspection. It records the fixed baseline partition level, and the historical graph now carries the candidate fingerprint. Analysis and audit identity digests and the comparison's exact side projections remain the join keys. The README documents verification by deterministic regeneration, including why the content digest alone does not establish correctness. A future consumer can work from compact derived artifacts and request evidence from the applicable bundle. No interactive layer was added.

## Reproduction

```bash
cd ~/dev/Gordian
source .venv/bin/activate
bash build.sh --validate
sha256sum .build/gordian-engine .build/target/release/gordian
bash test.sh --python-only
RUSTUP_TOOLCHAIN=1.99.0 bash test.sh
python tests/benchmark_compare.py
d=~/maps/gordian-p4-acceptance/hardening
./gordian verify "$d/before"
./gordian verify "$d/after"
PYTHONHASHSEED=317 /usr/bin/time -v ./gordian compare "$d/before" "$d/after"   --lens behaviour --detail complete --output "$d/manual-replay.json"
cmp "$d/manual-replay.json" "$d/behaviour.json"
PYTHONPATH=. python "$d/profile.py" "$(dirname "$d")"
python "$d/check_bawi.py"
```

PASS for final P4 acceptance. No outstanding acceptance blocker. Larger comparisons still pay the cost of decoding two canonical bundles, and missing diagnostic locations still limit coverage attribution. Neither limitation requires a change to the canonical format.

---

# Gordian P4 local acceptance

## Integration and gates

The review ZIP passed CRC checks. Its SHA-256 was `72582ece73f4c0bee77df263e359ff6bd22698f1d18299020c002e60c7b7be1a`. The existing source directory had no Git metadata. Its P3.1 content was recorded at `7ef0d03` on `p4-acceptance` before integration. Comparing the distribution with that tree found no superseded files to remove. The virtual environment and native build products were retained.

| Check | Result |
|---|---|
| Supplied combined Python suite | PASS, 67 tests in 3.429 s |
| Final `bash test.sh --python-only` | PASS, 69 tests in 2.948 s |
| Final `RUSTUP_TOOLCHAIN=1.99.0 bash test.sh` | PASS, 69 Python tests and structural, original, extended and compilation-context HIR witnesses. Structural repeat, independent vault export, four lenses, audit and context also passed. |
| Pinned upstream checksum and Rust revision | PASS, upstream archive checksum and Rust 1.99.0 commit `b940084d7eb6a299eb4bfeb8e34901bc051e7ac4` |
| New native release build | NOT RUN. Reused the installed extractor. Its SHA-256 matched the Cargo release artifact (`db6d4963f0178b9ceab9902c49d94b844f41720aa8600bd409bb501b45d34242`). Cargo dep-info points to the pinned upstream source and owned engine. The archive, lockfile, owned Rust and patches were byte-identical to the local baseline. Original build invocation was unavailable. |
| `cargo fmt --package gordian -- --check` in patched pinned workspace | FAIL. Inherited formatting differences in the unchanged owned Rust source. |
| `cargo clippy --offline --locked --release -p gordian --no-deps -j 5 -- -D warnings` | FAIL. Ten inherited diagnostics in unchanged Rust, including disallowed standard collections, a needless borrow and a collapsible conditional. |
| Extraction and verification without NetworkX | PASS in a clean temporary venv |
| Bawi workspace and file comparison without NetworkX, Cargo or rust-analyzer on PATH | PASS using the clean venv and a Python-only PATH |
| Hash-seed determinism | PASS. Real Behaviour complete JSON and evidence Markdown matched byte-for-byte with seeds 1 and 317. Synthetic fixtures also check enumeration order, dependency-derived context identity changes, relocation and ambiguity. |
| Historical vault file graph | PASS. Independently recomputed all 1,381 candidate directed pairs and checked every source note's outgoing wiki links, 348 current notes, status and role metadata, and graph filter. |
| Native Obsidian visual | PASS. Native Windows Obsidian 1.12.7 displayed the graph, History and connection source properties from an isolated local vault copy. Opening the WSL UNC location directly failed in the application with EISDIR. Screenshots are retained with the acceptance artifacts. |

The comparison reuses canonical evidence, the one projection, scope measurement, partition and audit discovery, and the shared renderer. Retained pair evidence is recovered from each recorded projection and pair. Emitting each side's unchanged composition and occurrence ID lists added 4.06 MB to the synthetic artifact and 2.45 MB to the Bawi Behaviour artifact. Unchanged file and entity inventories still contribute to complete size. Both verified snapshots remain in memory and even a single-file CLI comparison loads both bundles.

Aggregate coverage differences formerly prevented all rediscovery and were checked asymmetrically. Both sides now contribute to the warning. Stable capture status with count changes permits explicitly qualified partition overlap. Degraded captures still withhold evolution, including when the candidate analysis is supplied. Missing pair observations remain qualified. Seam entity evidence now uses the same crossing filter as contextual retrieval. Activity rows retain selected context membership and isolation changes. Briefings omit workspace-only zero boundary metrics and alternate pair directions and change statuses. Two focused Python regressions cover rediscovery under changed coverage and retained projection references.

## Bawi capture and comparison

Baseline `f3af910c4a3cc65eacd27096bd2e2a752e602381`, “Read recovery worker state in one consistent snapshot.” Candidate `5408d7db189bc7b8ea2c3d1807c542da834482bd`, “Fold the connection controller into the per-peer transport records.” This adjacent refactor changed 26 Rust files with no manifest, lockfile or toolchain changes. The smaller responsibility transfer provides a more direct witness than BAW-125 Stage E, which changes worker scheduling, handoffs, crypto and socket I/O across 36 files.

Both isolated captures used one pinned engine, Rust 1.99.0, Linux x86-64, workspace defaults, offline locked Cargo and no test-target capture. All 72 canonical context records matched exactly, with zero added, removed, changed or excluded contexts and no dependency topology change. Each snapshot independently verified. The independent checker compared every captured workspace file byte-for-byte against its Git revision. Fingerprints were `ab6a8de72c4011f1c05d3f6288237cc1e108188ce5bff437eb55ecb4fab0d334` and `d5d6e90c6764291bb939a5974e93343906e4f2ded361f2609f345c51c2ab3a22`.

Both captures are `partial_static`, with no omitted units, macro errors or unresolved reference sites. Definition diagnostics decreased 207 → 206, lowering and semantic diagnostics stayed at 42 and 5, and unresolved relationships increased 552 → 553. The comparison reports partial comparability and marks missing pair observations as no longer observed. An active new implementation file and an inactive new test file account for the inventory/activity difference. Existing file activity classification and context membership were unchanged.

| Observation | Baseline → candidate |
|---|---|
| Captured source | 346 → 348 files, 24 modified, 2 added, 0 removed or relocated |
| Physical source lines and bytes | 144,178 → 144,083 lines. 5,252,389 → 5,247,735 bytes. |
| Behaviour directed pairs | 1,372 → 1,381. 1,338 retained, 23 composition changes, 20 observed additions, 11 no longer observed. |
| Combined directed pairs | 2,468 → 2,478. 2,425 retained, 32 composition changes, 21 observed additions, 11 no longer observed. |
| Behaviour relationship composition | 1,389 → 1,391 calls. 5,593 → 5,579 field references. 4,208 → 4,209 methods. 53 function item values on both sides. |

Independent canonical scans reproduced both lenses, pair composition, and all changed pair evidence IDs. The unchanged crypto `datagram.rs` received two calls to `generate_attempt_id` from `connection.rs` at baseline (evidence prefixes `425753a8c85e`, `ed6752897f77`). The candidate has two calls from new `attempt_authority.rs` (prefixes `64302eb24864`, `83700b31421d`). The Git diff and captured owning functions corroborate the transfer. A Behaviour pair from `commands.rs` to `sessions/lifecycle.rs` retained its composition despite origin span and ID movement. The comparison reports 7,207 qualified entity correspondences, 763 ambiguity groups and 9 changed corresponding entity groups. These report grouped observations only. The two sides' similarly purposed attempt helpers have no inferred historical entity match.

File exercises covered substantially changed `connection.rs`, unchanged `paths.rs` with new and changed incoming references, newly added `attempt_authority.rs` via `--related-file`, and edited `secure_engine/handle.rs` with no changed Behaviour pair. The 4 KiB JSON `connection.rs` evidence showed ten pair summaries and zero detailed records. Narrowing to `datagram.rs` returned both baseline call groups in 2.2 KiB. `paths.rs` returned three detailed records in 3,515 bytes. Candidate-only file selection remains a related-file query rather than a baseline-fixed scope.

## Fixed scopes, rediscovery and displacement

The Behaviour partition used unweighted Louvain (NetworkX 3.6.1, resolution 1.0, seed 0) and the audit was seeded at `secure_engine/peer_transport.rs` with a 1,500-line budget. The independent checker verified original and candidate fixed membership, source size, directed internal and boundary counts, external files, reciprocity, cohesion, conductance and concentration across the fixed scope, complement and workspace. Undefined whole-workspace conductance and concentration remained null.

| Fixed scope | Members | Lines | Bytes | Internal | Incoming | Outgoing | External files | Reciprocal | Cohesion | Conductance | Boundary concentration |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Peer transport community | 62 | 23,877 → 23,268 | 910,282 → 886,263 | 343 → 335 | 51 → 56 | 43 → 55 | 37 → 38 | 5 → 5 | .0907 → .0886 | .1221 → .1440 | .1064 → .0991 |
| Adjacent seam endpoint scope | 63 | 28,643 → 28,640 | 1,086,136 → 1,086,000 | 383 → 383 | 198 → 201 | 198 → 199 | 89 → 90 | 31 → 31 | .0981 → .0981 | .3345 → .3369 | .0833 → .0825 |
| Peer transport island | 7 | 1,497 → 1,589 | 58,160 → 61,970 | 16 → 16 | 42 → 43 | 41 → 44 | 27 → 28 | 2 → 2 | .3810 → .3810 | .7321 → .7414 | .2410 → .2184 |

The fixed seam had 76 crossing pairs on both sides. Evolving seam overlap was independently checked from directed pairs. At the coarsest level, 22 community overlaps included three baseline communities spanning multiple candidate communities and three candidate communities receiving members from multiple baseline communities. The selected baseline community contributed 59 and 3 members to two candidate communities. The island rediscovered with the same seed and budget, yielding 8 files and 1,384 lines, with 5 fixed-member overlaps and 26 omitted adjacent candidates. Its reported Combined measurement was 18 internal, 67 incoming and 48 outgoing pairs. Its budget and membership are distinct from the fixed Behaviour measurements.

The 62-file community lost 609 lines and 8 internal pairs. Its complement gained 514 lines with internal pairs stable at 935. The community cut gained 17 directed pairs, and the workspace gained 9. The smaller `connection.rs` (754 → 56 lines) and the moved calls support consolidation of attempt authority in the peer subsystem, alongside more coupling across this particular baseline boundary. The smaller rediscovered investigation makes the work easier to scope. The evidence does not establish greater subsystem independence or runtime equivalence.

## Context economy and execution costs

Fresh CLI bytes, including the final newline. All outputs decoded as UTF-8, the JSON parsed, pair and record omission totals reconciled, and source reproduction was zero. Markdown includes multibyte arrows. A 32-byte budget failed explicitly and wrote zero stdout bytes.

| Ceiling | Markdown bytes / changed pairs shown | JSON bytes / changed pairs shown |
|---|---:|---:|
| 2 KiB | 2,039 / 4 of 54 | 1,927 / 2 of 54 |
| 4 KiB | 4,057 / 17 of 54 | 3,907 / 10 of 54 |
| 8 KiB | 8,111 / 41 of 54 | 7,998 / 26 of 54 |

Metadata still takes much of 2 KiB. The 4 KiB briefing gives real change examples across statuses and clear scope and confidence bounds. Related-file retrieval provides depth when pair breadth consumes the evidence budget.

| Measurement | Result |
|---|---:|
| Bawi captures, baseline / candidate | 29.28 / 26.26 s |
| Both bundles loaded and verified in process | 4.06 s |
| Behaviour comparison including correspondence and measurements | 2.96 s |
| Candidate projection / Louvain and partition measurements | 0.053 / 0.807 s |
| Markdown briefing / complete JSON serialization | 0.0022 / 0.0240 s |
| Fresh Behaviour / Combined complete CLI | 6.49 / 6.36 s |
| Fresh Behaviour / Combined peak resident memory | 635,776 / 640,472 KiB |
| Bawi complete Behaviour / Combined bytes | 2,916,669 / 3,458,005 |
| History vault command with rediscovery, time / peak RSS | 9.29 s / 651,148 KiB |
| Synthetic load / compare / JSON briefing serialization / fresh CLI | 0.308 / 0.439 / 0.0041 / 0.783 s medians |
| Synthetic peak process RSS / complete bytes | 146,184 KiB / 2,115,818 bytes |
| Synthetic changed pairs | 235 detected. Markdown 22 shown in 4,022 bytes. JSON 14 in 4,070 bytes. |

Wall/RSS observations are local samples, with some concurrent validation. The synthetic benchmark has 500 files and 10,400 → 9,984 records. It checks output economy separately from native HIR. Total agent token consumption was not measured.

## Reproduction

From this checkout with the pinned engine installed:

```bash
source .venv/bin/activate
d=~/maps/gordian-p4-acceptance
bash test.sh --python-only
RUSTUP_TOOLCHAIN=1.99.0 bash test.sh
python tests/benchmark_compare.py
./gordian verify "$d/before"
./gordian verify "$d/after"
./gordian compare "$d/before" "$d/after" --lens behaviour
./gordian compare "$d/before" "$d/after" --lens combined --detail complete --output "$d/combined-replay.json"
./gordian compare "$d/before" "$d/after" --lens behaviour --file connection.rs --related-file datagram.rs --detail evidence --max-bytes 4096
./gordian compare "$d/before" "$d/after" --before-analysis "$d/before-analysis.json"   --before-audit "$d/before-audit.json"   --island i-f93b0bf9d238166f19c021cc5cf07395cd63316ef06c1b200e7c842007738254   --rediscover --detail complete --output "$d/island-replay.json"
./gordian compare "$d/before" "$d/after" --before-analysis "$d/before-analysis.json" --rediscover --vault "$d/history-replay"
python "$d/check_bawi.py"
```

To recapture, create detached Bawi worktrees at the recorded hashes and run `RUSTUP_TOOLCHAIN=1.99.0 ./gordian extract WORKTREE --output FRESH_BUNDLE --trust-workspace --offline` once per revision. The retained directory has both canonical snapshots, complete lens and fixed/evolving scope JSON, bounded file and workspace examples, native logs, the independent checker and the history vault. Fresh output names are required. Schema 2 and static coverage still bound all conclusions.

---

## Acceptance decision

PASS for the P4 architectural comparison workflow on the selected Bawi refactor. The responsibility transfer is observable from independently verified canonical evidence, and fixed-scope measurements expose the coupling increase that accompanies the source consolidation. The strict native hygiene gates remain FAIL on inherited Rust. A fresh pinned release build was NOT RUN. Full acceptance remains open on those gates.

## Supplied P4 review record (before local acceptance)

Input: `Gordian-P3.1-review(1).zip`, SHA-256 `c44325110b8e5d650ea1db0bc3181d4324ffca9312f4bfe28ff33d5d083a8625`. Source distribution, not a Git checkout. P4 adds historical comparison without changing the pinned extractor, canonical snapshot schema or analysis/audit schemas.

## Implementation

`compare.py` owns transient correspondence, inventories and comparison orchestration. It reuses `Evidence`, `graph.project`, `measure.prepare/scope`, `analysis.analyse/validate_analysis`, `audit.discover/validate_audit/seam_measure`, `roles.classify`, and context grouping and rendering. `context.render` has one optional Markdown-entry formatter, so P3.1 and P4 share the same exact serialized byte accounting. The existing vault exporter accepts a freshly computed historical comparison; the candidate projection alone defines current links. No new runtime dependency, persistent index, background process, parser, alternate graph or compatibility layer. Comparison schema 1 binds snapshot fingerprints, parameters and analysis/audit identities with a content digest. Existing schema-2 snapshots and schema-3 analysis/audit artifacts remain usable.

Context IDs include dependencies; uniquely equivalent observed configuration can correspond despite dependency/version changes. Schema/engine/platform/toolchain incompatibility withholds semantics; unmatched contexts are excluded. Omitted units, diagnostics, coverage and membership qualify missing evidence. Full environment and local extractor binary identity are not captured. File relocation is unique exact-content correspondence (not Git intent); generated outputs and external sources are excluded from inferred relocation. Entity grouping is restricted to uniquely corresponding captured definitions, not occurrence continuity. Fixed scopes, candidate community overlap, fixed/evolving seam measures and optional island rediscovery preserve original policy and membership separately. Whole-workspace and outside-scope measures expose possible displacement without declaring architectural quality. Source sums are partial if captured bytes are unavailable.

## Executed validation

- PASS: original 47 Python regression tests (unchanged tests; first full run 24.766 s); an intermediate combined 63-test run passed in 26.922 s.
- PASS: final P4-specific 20-test suite, 4.573 s. Fixtures cover identical/modified source, scope and complement measures, directed additions/removals/composition, context configuration/topology, target/schema mismatch, test-capture changes, degraded diagnostics, shifted entity spans, exact and ambiguous relocations, unavailable source, split/merge overlap, seam and audit scope, removed seed, foreign artifacts, byte budgets, evidence accounting, vault graph equality, hash-seed and enumeration determinism, and ordinary CLI without NetworkX.
- PASS: Python compilation of changed modules; pinned upstream archive SHA-256 check.
- NOT RUN: native Rust build, native Rust semantic witnesses, genuine Bawi before/after comparison, native Obsidian UI. No Rust toolchain/built engine or two Bawi snapshots were present in this environment. The synthetic fixtures are not HIR output. No native semantic or application compatibility claims follow from these checks.
- The final combined invocation following the last P4 changes did not return a result before the tool deadline; the final 20-test P4 run and earlier complete runs are the recorded results unless a subsequent completed run is appended below.

## Synthetic comparison benchmark

`python3 tests/benchmark_compare.py`: 500 files, one synthetic context, 10,400 baseline records, 9,984 candidate records; 2,600 baseline directed pairs. Independently prescribed 104 removals and 131 composition changes, all 235 detected. Three trials; medians in seconds. No native extraction time is included.

| Metric | Measured |
|---|---:|
| Load and verify both bundles | 0.38252 s |
| Comparison | 0.59817 s |
| JSON briefing serialization | 0.00474 s |
| Fresh CLI | 1.63134 s |
| Markdown briefing bytes | 4,013 |
| JSON briefing bytes | 4,095 |
| Complete artifact bytes | 6,179,721 |
| Benchmark process peak RSS (KiB) | 229,676 |
| Markdown changed pairs presented / omitted | 20 / 215 |
| JSON changed pairs presented / omitted | 13 / 222 |

Peak RSS is the benchmark process holding both snapshots and the complete comparison, not an isolated CLI memory measurement. The compact briefing deliberately omits most of 235 changed pairs; the complete artifact is roughly 6.18 MB because it retains canonical references for both sides, including retained pairs. No agent token-consumption claim. The synthetic workload has only one context and does not establish Bawi-scale costs.

## Local acceptance

```bash
cd Gordian
chmod +x gordian rustc_capture.py build.sh test.sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-analysis.txt
bash test.sh --python-only
python tests/benchmark_compare.py
bash build.sh
bash test.sh
# Capture before and after on actual revisions using the same flags and trusted worktrees.
./gordian extract ~/dev/Bawi-before --output ~/maps/bawi-before --trust-workspace
./gordian extract ~/dev/Bawi-after --output ~/maps/bawi-after --trust-workspace
./gordian verify ~/maps/bawi-before
./gordian verify ~/maps/bawi-after
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --lens behaviour
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --lens behaviour --detail complete --output ~/maps/bawi-p4.json
./gordian compare ~/maps/bawi-before ~/maps/bawi-after --lens behaviour --vault ~/maps/bawi-history
```

Independently inspect changed source and canonical relationships from both bundles, capture settings and coverage, then open the history vault in Obsidian and confirm that only candidate-projection links form the graph. Compare a baseline audit island with `--before-analysis`, `--before-audit` and `--island`; repeat with `--rediscover` for the distinct evolving-scope question.

## Remaining limitations and implementation choices

- Historical correspondence is intentionally conservative; no fuzzy rename, generated-file relocation or external-definition history. Same path and unique captured semantic descriptors are not proof of unchanged responsibility or associated-item ownership. Entity changes cover corresponding endpoint groups; unmatched entities/records are explicitly inventoried, not claimed as exact semantic additions/removals.
- Schema 2 preserves incomplete extraction coverage and limited provenance. Diagnostics are global as well as file-level where available; changed diagnostics can conservatively qualify unrelated missing observations. Missing local engine/environment information prevents stronger equivalence guarantees.
- `--file` is baseline-relative, not a candidate-only scope selector. Candidate-only files can be examined via whole-workspace comparison and related-file evidence filtering. The comparison vault is a common-context candidate projection, not an overlay on the full candidate analysis. Native interaction and removed-edge overlays belong to P5.
- `--detail evidence` presents changed pair groups and corresponding entity-count changes, not every unchanged occurrence or external semantic relationship. Full snapshot references are available for manual retrieval. Enrichment measurements and evidence are separate in complete mode. Historical comparison artifacts are outputs only; they are regenerated from their inputs, not trusted as independently imported semantic records.
- Coverage comparison does not measure recall or prove behavioural equivalence. Synthetic tests are focused, not an exhaustive execution of every possible fixture combination in the P4 specification. Native acceptance remains necessary before declaring a release fully validated.

---

# Previous P3.1 validation (historical, not P4 results)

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

## P5 review — Observatory

Input: recovered Gordian-P4-review.zip plus proposed Gordian skill. The hardened `3156fd9f0247393afd1c9c647a94c294e5a1b84e` checkout and genuine Bawi comparison artifacts were unavailable. Existing `snapshot.py` and `compare.py` were not modified. The integration patch is against the review archive, not verified against the hardened checkout. Retain hardened semantic and fingerprint fixes on integration.

**PASS:** `./test.sh --python-only` — 71 tests (67 existing + 4 export), 45.045 s. Covers current and historical deterministic export, progressive evidence and block limits, fixed scope and qualified absence, stale analysis rejection. `npm run test:model` — 7 tests; strict TypeScript compilation of artifact/atlas/handoff/layout modules and Core-generated fixture consumption in Node. Covers catalog and block integrity, exact evidence/source retrieval, mixed-cut pair conservation, history, bounded handoff and large synthetic fixture. A discovered external-file correspondence mismatch was corrected by retaining full canonical correspondence lazily and limiting the spatial mapping to workspace files; the final model suite passes.

Synthetic observation: 500 files, 2,600 directed pairs, 10,400 records; 15,558,897 bytes exported (Core generation 1.521 s). Three startup reads totalling 1,237,978 bytes; model load 27 ms; mean cut computation 2.82 ms; sampled Node heap 17,170,232 bytes. These are single-run model measurements, not browser, GPU, native Obsidian, layout, or RSS measurements.

**PASS (syntax only):** `tsc --noCheck --noEmit -p tsconfig.json` for the complete TypeScript source; this does not type-check external APIs.

**BLOCKED:** npm registry DNS (`EAI_AGAIN`); full dependency installation, actual Three.js/Obsidian type checking, production bundling, transitive lockfile and dependency-backed layout test not run successfully. No built plugin is supplied. **NOT RUN:** native Rust/HIR validation, real Bawi comparison, Windows-local native Obsidian installation, WebGL performance, picking/visual quality, context loss and lifecycle acceptance. See `obsidian/README.md` for the acceptance checklist. Native acceptance is necessary before release.

Review scope limitations: actual endpoint/delta history rather than interpolated history scrubbing; entity exploration in contextual inspector rather than in-scene entity constellation. Artifact-only desktop workflow; no direct execution. Selective luminous shader geometry rather than postprocessing bloom. Visible `gordian/` artifact directory uses public vault adapter and opt-in export. The current exporter rejects oversized individual members rather than silently clipping. Full dependency build and native UX may reveal additional defects. This is review source, not a production-accepted plugin.

## P5 Observatory redesign

The plugin's rendering, layout, interaction and UI were replaced: one sleeping force layout (`physics.ts`), a shader-instanced renderer, semantic zoom, sidebar and object dashboards. Core (`export.py`, analysis, schema 2) is unchanged.

**PASS:** `npm run build` (strict `tsc` + bundle; `dist/` 723 KB JS). `npm run test:model` 10/10. `npm test` 12/12, adding physics. `PATH=.venv/bin:$PATH ./test.sh --python-only` 74/74. The new oracles check pair conservation across explicit, semantic and full expansion. They also check each community's internal, incoming, outgoing and evidence counts against Core metrics and records, file summaries against raw pairs, null rather than zero for missing data, short references with exact provenance, a deterministic layout with exact anchors, community separation (mean distance 47 within vs 346 between on the 500-file fixture), isolates outside the body, a thin disc, and physics that starts asleep, follows a held drag exactly and returns to sleep. Layout settle takes 0.79 s for 500 files.

**Headless browser (not native Obsidian):** the real view code ran with an Obsidian API stub in Chromium 1228 with SwiftShader WebGL2, against `fx/large-vault` and fresh Bawi exports from `~/maps/gordian-p4-acceptance` (audit export of `f3af910c`; history `f3af910c → 5408d7db` with fixed island `i-f93b0bf9…`). Driven through the DevTools protocol, these passed:

- community, file, seam, island, dependency and history dashboards
- Escape, which restores the pre-focus camera exactly
- semantic zoom down to file scale (Bawi: 127 → 181 nodes, 20 → 407 connections)
- dragging and returning to sleep within 5 s
- 2D/3D, search, pinning and boundary-only, back/forward, theme switching, 1280×720 and 900×700
- three close/reopen cycles: canvas removed, listeners back to baseline, heap stable at about 5.2 MB
- idle with no render loop and no simulation

Edge picks were 20/20 exact. Node picks with every file shown at whole-workspace zoom were 442/500 and 335/346 exact; the rest are genuinely overlapping files (≤1.5 px apart) and resolve when zoomed. Two defects were found and fixed this way: back-face culling of edge ribbons, and semantic zoom collapsing communities whose centre left the view. The harness was a scratch tool and is not part of the repository.

**NOT RUN:** native Obsidian installation and visual acceptance on real hardware, GPU frame timing (SwiftShader orbit about 32 ms/frame is software rasterisation, not a GPU result), high-DPI rendering, context-loss recovery, and native Rust/HIR witnesses (Core is unchanged).


## P7 — ECMAScript semantic frontend (2026-12-03)

P6 base: `9f82364e3cca7f8a7893a68493e66a61bae39039`. ECMAScript implementation and witness revision: `a23e4f67b65a91ada024fd85ec19bd319c171cb8`. [GitHub Actions run 47024121122](https://github.com/Juunuu/gordian/actions/runs/47024121122), both jobs completed successfully. Node 22, locked TypeScript 5.9.3, Python 3.12, NetworkX 3.6.1.

**PASS:** four independent ECMAScript witness groups (canonical Unicode offsets, inferred JavaScript/module aliases/re-exports/CommonJS/external declarations and unavailable sources, configured TypeScript/overloads/contracts/inactive sources/full offline pipeline/historical compatibility, project references). Includes repeat extraction, independent executable and integrated CLI, four projections, analysis/audit verification, bounded context, historical comparison and Markdown/Observatory export. **PASS:** 76 Python tests; 18 Observatory tests, strict TypeScript compilation and production build. No native Rust engine built or invoked in these jobs.

**PASS:** actual Observatory self-capture, snapshot and all four analysis verifications, audit, context, export and actual ArtifactStore load plus lazy pair evidence. One context, 22 workspace files (89 total source descriptors), 6,269 entities, 19,060 relationships: 7,816 resolved, 10,530 contract, 361 unresolved, 353 indirect. Distinct directed workspace pairs: combined 41, behaviour 33, structure 27, API 39. Behaviour audit: three seams and three islands.

Single GitHub-hosted run measurements (not a benchmark distribution): frontend 4.327 s, integrated extraction including verification/default vault 6.24 s wall, peak RSS 448,820 KiB; snapshot 15,365,045 B; map including default vault, four analyses and audit 16,672,005 B; Observatory export 23,635,411 B; evidence briefing 4,062 B against 4,096 B budget. TypeScript compiler/declaration loading has a significant memory cost. No persistent cache.

**NOT RUN:** Bookling real-project capture (private repository, branch `dev/tauri-persistence` inspected at `18a532762454a6387b685df7b09045333f235bc6`; package uses ES modules and `#bookling/*` imports, but authorised checkout into the runner was unavailable). P7 does not modify Bookling. Native Rust build/Clippy and native semantic witnesses were not rerun; native producer and shared core are unchanged from P6 and the portable suites pass. Representative Bawi regression, Bookling resource/architectural acceptance and physical Obsidian desktop acceptance remain outstanding. No Python frontend or polyglot orchestration added.

Reproduce: `npm ci --ignore-scripts --prefix frontends/ecmascript`; `npm test --prefix frontends/ecmascript`; `bash test.sh --python-only`; `npm ci --ignore-scripts --prefix obsidian`; `npm test --prefix obsidian`; `npm run build --prefix obsidian`. The temporary GitHub Actions workflow was removed after acceptance. For the exact historical self-capture and loader commands, see the [validated workflow revision](https://github.com/Juunuu/gordian/blob/5ec581dd041ada1ffa207871af21ee1d16a8e7d6/.github/workflows/p7-check.yml). Subsequent validation is performed locally.

## P8 — Python semantic frontend (2026-12-03)

Base: P7 `e0f4479251516ac6f0316268dbd4f9844604f8aa`. No canonical schema, analytical core, Rust/ECMAScript frontend or Observatory modifications. Python producer: 729 physical lines in two production files, Jedi 0.20.0 and Parso 0.8.7. The local runtime is CPython 3.13.5 on Linux, NetworkX 3.6.1. Direct Git checkout was unavailable; the frontend, tests and exercised core modules were reconstructed from GitHub file contents and their Git blob hashes verified.

**Executed, passed:** seven independent Python semantic witnesses, including ambiguity, forward-reference uncertainty, namespace/src/stubs and extensionless scripts, dependency configuration, byte offsets and deterministic repeat, nonexecution of inspected source and interpreter hooks, and an actual native extension with a detectable initialization side effect. Final suite: 7/7 in 8.91 seconds. A two-file independent capture also succeeded with PATH=/nonexistent, using only the absolute trusted Python executable. Canonical verification, all four file projections, Behaviour community analysis and its structural validation passed on actual observations. With site packages disabled (python -S), verification, projection and validation of the saved structural analysis passed with both Jedi and NetworkX unavailable.

**Partial self-analysis:** 11 files from Gordian, not a full repository capture: common, snapshot, evidence, graph, measure, naming, analysis, roles and the Python frontend's two modules plus its earlier test file. Final production frontend version. Single-run measurements (not a distribution):

| Measurement | Result |
| --- | ---: |
| Wall time (worker) | 16.21 s |
| Peak worker RSS | 219,576 KiB |
| Workspace / nonworkspace sources | 11 / 44 |
| Entities | 1,499 |
| Relationships | 4,312 |
| Resolved / contract / indirect / unresolved | 2,511 / 1,343 / 72 / 386 |
| Semantic errors | 0 |
| Directed pairs (combined / behaviour / structure / API) | 21 / 21 / 0 / 21 |
| Canonical bundle including captured sources and run.json | 5,209,013 bytes |

Behaviour produced three final communities: graph/analysis/measure/naming/evidence; Python frontend/tests/common/snapshot; isolated roles.py. Seven directed pairs connect the former core community to the latter via common and snapshot. This is useful evidence of the common canonical boundary, not proof of the whole architecture. The small captured subset has no cross-file Structure pairs; the semantic witnesses independently cover inheritance and annotation relationships. The extensionless CLI is covered synthetically but not in this real subset.

**NetworkX:** attempted an actual copy of the installed 3.6.1 source (580 Python files). An intermediate frontend run timed out at 240 seconds with no published bundle; sampled worker RSS reached 1,092,044 KiB, not a measured peak. This motivated compact ASCII position indexes and per-file AST processing. Final full-scale extraction, resource distribution and NetworkX architectural findings are outstanding.

**Not executed:** integrated CLI capture; full Gordian self-analysis; audit, context, historical comparison/configuration compatibility through the core, Markdown/Observatory export and artifact loading from Python observations; existing Python core, ECMAScript and Observatory acceptance suites; cross-platform and Python-version matrix; native Rust acceptance (unchanged); physical Obsidian acceptance. No hosted runner or workflow was introduced. External input stability remains incomplete. P8 is an implemented and independently witnessed producer, not full P8 real-project acceptance.

Reproduce locally from a trusted checkout and fresh output paths:

```bash
python -m pip install -r requirements-analysis.txt
python -m pip install -r frontends/python/requirements.txt
python -m unittest discover -s frontends/python/tests -v
bash test.sh --python-only
npm ci --ignore-scripts --prefix frontends/ecmascript
npm test --prefix frontends/ecmascript
npm ci --ignore-scripts --prefix obsidian
npm test --prefix obsidian
npm run build --prefix obsidian

map="$(mktemp -d)/gordian-python"
./gordian extract "$PWD" --frontend python --output "$map"
./gordian verify "$map"
for lens in combined behaviour structure api; do
    ./gordian analyse "$map" --lens "$lens"
    ./gordian verify "$map" --analysis "$map/analysis-$lens.json"
done
./gordian audit "$map" --analysis "$map/analysis-behaviour.json"
./gordian verify "$map" --analysis "$map/analysis-behaviour.json" --audit "$map/audit-community.json"
./gordian context "$map" --file gordian --detail evidence --max-bytes 8192
./gordian export "$map" --analysis "$map/analysis-behaviour.json" --audit "$map/audit-community.json" --output "$map-architecture"
./gordian export "$map" --analysis "$map/analysis-behaviour.json" --observatory --output "$map-observatory"
# Capture another revision with identical semantic settings, then compare.
# ./gordian compare "$map" /path/to/second-bundle --lens behaviour
# For NetworkX, use an unmodified checkout of release networkx-3.6.1.
# python -I frontends/python/extract.py /path/to/networkx --output /path/to/fresh-bundle
```

Observatory loader acceptance must use the generated Python artifacts in addition to its existing tests. See the Python frontend README for exact execution assumptions and semantic limitations. No P9/P10 changes.

## P9 — Polyglot workspaces (2026-12-03)

Base P8: `2a3e8d9fafd08a7e5bcda2bebb4c29ad4f30d99a`. The implementation retains schema 3 and independent producer bundles, adds discovery, offline composition, common-root Rust normalization, producer-scoped comparison warnings, and Observatory language filters and presentation. No new dependencies or hosted workflows. Synthetic composition/discovery/publication witnesses are in `tests/test_polyglot.py`. Run `bash test.sh --python-only` and the existing frontend and Observatory test commands above. Full repository capture (with explicit Rust trust), Bookling nested Tauri capture, Bawi native regression, deterministic repeat, historical compare and physical Observatory acceptance are required; no claim of executed acceptance is made here.


### Executed focused P9 witnesses

Implementation revision: `bed67b55755de239ddfa3570e150f7773a917c7c`. Direct checkout in the execution container was unavailable (GitHub DNS/network failure); no native Rust compiler or pinned ECMAScript dependencies were available there. Ten modules were reconstructed from repository contents and verified against the exact Git blob hashes: common.py, snapshot.py, compose.py, capture.py, graph.py, evidence.py, frontends/python/project.py and the three discovery hooks. The eight capture/discovery/validation modules passed Python compilation; graph and evidence were also imported and exercised. CPython 3.13.5.

**PASS**, focused synthetic witnesses (not a full acceptance run):
- Byte-identical canonical output and equal fingerprints for reversed bundle input ordering; shared source deduplication, union of roles/context membership, preserved relationship IDs and typed evidence; all four unchanged graph projections and captured source excerpts.
- Rejection of conflicting source bytes, duplicate capture names and tampered captured source.
- Actual discovery hooks: JS/TS, extensionless Python, two independent nested Cargo scopes with a workspace member; excluded target tree; detected source change.
- With synthetic producer invocations, no published output on producer failure, changed discovery inputs or changed live captured source.
- Producer-specific option routing and rejection of attempts to override the staging destination or common root.
- The compatibility/unresolved-origin and directed-pair-change functions were reconstructed as exact source fragments (matching length and FNV-1a checks of the remote text). With real Evidence, graph and composed bundles, a degraded producer's missing relationship was classified as no-longer-observed while the other producer's missing relationship remained an observed-removal.

**Not executed:** the complete committed test_polyglot.py suite, CLI/default-vault publication success path, full core regression suite, actual native Rust/ECMAScript/Python mixed capture and repeat, real-project historical comparison, Observatory TypeScript build and artifact loader/UI acceptance. P8 full-scale Python performance acceptance also remains outstanding. These are limitations of validation, not claims of completion.

## P10 — Cross-language boundaries (2026-12-03)

Implementation revision: `94e513b2f911c5bd3e12bbb524330f0ad874b0f7`, based on P9 `abd3ba5edde550dcbdff3adf776706a2469469de`. Adds independent post-composition boundary resolvers for Tauri command contracts and explicit subprocess script contracts, canonical provenance/coverage, comparison qualification, Observatory presentation, and regression witnesses. Schema 3, independent producers, graph projection, analysis and audit are retained. Existing Rust method and macro observations are reused rather than introducing another native extractor. No new dependencies or workflows.

**Executed focused validation (PASS):** direct repository checkout was blocked by DNS/network failure in the execution container; native Rust and the pinned frontend/plugin toolchains were unavailable. Nine reconstructed files matched their exact committed Git blob hashes: common.py, snapshot.py, compose.py, graph.py, evidence.py, the three boundaries package files, and tests/test_boundaries.py. Four committed test methods ran successfully:
- test_tauri_and_process_contracts_and_lenses
- test_reject_unregistered_commented_ambiguous_and_wrong_method
- test_offline_order_and_legacy_producer
- test_integrity_of_report_and_origin

The historical correspondence, compatibility, unresolved-origin and directed-pair-change functions were reconstructed from compare.py (matching length 13628 and FNV-1a 2280221355 for the concatenated source fragments). The probe exercised the actual functions with the committed synthetic fixture and verified that changed Rust compatibility and unresolved Tauri coverage qualify the missing Tauri pair as no-longer-observed, while the independent subprocess pair remains retained without boundary warnings. This was not an execution of the complete compare command.

**Not executed:** the complete test_boundaries.py suite (including CLI publication and full historical comparison), existing regression suites, pinned ECMAScript/Python frontend tests, live Rust Tauri method/macro span validation, full Bookling and Gordian captures, real-project historical comparisons, Observatory TypeScript build/loader and physical desktop acceptance. P10 is implemented and partially witnessed, not fully accepted. P9 acceptance gaps remain.

Supported Tauri declarations and subprocess path expressions are deliberately conservative; dynamic dispatch, ambiguous registration, arbitrary subprocess commands and unsupported bindings do not establish resolved relationships. See CONTRACT.md for the precise initial scope. Recapture older language producer bundles to obtain P10 candidates.

Local acceptance from a trusted checkout:

```bash
bash test.sh --python-only
python -m unittest discover -s frontends/python/tests -v
npm test --prefix frontends/ecmascript
npm test --prefix obsidian
npm run build --prefix obsidian
```

Use the existing P9 mixed-capture procedure with explicitly trusted Rust execution for Bookling and Gordian, verify the resulting bundles, compare repeated captures, and inspect the integration boundaries and supporting source spans in the Observatory. The live Bookling witness must confirm that native method/macro evidence has sufficient location fidelity for its registered commands.
