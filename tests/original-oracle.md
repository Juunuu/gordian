# Hand-authored oracle (not measured results)

Check semantic occurrences individually, not only aggregated file edges. `client` and `engine` both contain a state.rs and send; distinguish them by definition path. Record PASS, FAIL, or UNOBSERVABLE with source span and raw symbol evidence. Absence is not proof of no dependency.

| Site | Required fact / prohibition |
|---|---|
| client/calls.rs direct | transmit resolves to engine/state.rs send, or explicit re-export chain to it; direct call, not client/state.rs |
| client/calls.rs local | client/state.rs send, not engine/state.rs |
| client/calls.rs callback | references engine send; no direct call at this site |
| client/calls.rs indirect | calls function pointer; no proven concrete callee |
| client/calls.rs concrete | flush resolves to engine/implementation.rs; send references trait and may resolve to Socket implementation; never Relay as exact target |
| client/calls.rs generic | trait contract engine/api.rs; no unconditional concrete implementation |
| client/calls.rs dynamic | trait contract engine/api.rs; no unconditional concrete implementation |
| client/calls.rs expanded | macro dependency engine/macros.rs; generated send reference if supported, otherwise document missing coverage |
| client/calls.rs asynchronous | direct call to same-file direct; no fabricated cross-file edge |
| client/calls.rs unicode | byte/character position conversion preserves exact source span |
| client/platform.rs | Linux calls client/state.rs; Windows calls engine/state.rs; Android invokes engine macro; check each configuration independently |
| client/extra.rs | feature-disabled absent from active graph; enabled references engine/state.rs |
| client/unit.rs | test-only dependency to client/state.rs; no production edge based solely on test |
| client/tests/acceptance.rs | integration test reference to client/calls.rs; test target identity retained |
| client/src/bin/one.rs, two.rs | distinct target identities, no wrong main-to-main edge |
| client/src/orphan.rs | physically present; not semantically indexed as active code |
| base repeated | normalized, sorted facts identical; compare meaning, not raw protobuf ordering |

Additional probes required before Stage 0 exit: overloaded operators; proc-macro expansion and generated OUT_DIR code; include!/path aliases; duplicate and ambiguous SCIP symbols (synthetic index); malformed input and unresolved references; renamed dependencies; multiple target contexts; explicit production/test profiles; real Bawi subset; resource use. Use separate minimal fixtures where appropriate. No claims of exhaustive coverage.
