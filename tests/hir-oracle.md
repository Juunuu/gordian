# Extended HIR oracle — manually authored, not measured

All paths below relative to extended/. Inspect exact source ranges independently. Original oracle remains unchanged. These cases test semantic identity, activity and provenance beyond the original fixture. A correct result must not claim any forbidden target or active context. Record unresolved/unsupported behavior explicitly.

| Source site | Expected facts / forbidden assertions |
|---|---|
| client/src/shared.rs `run` | In library instance and bin `one`, `crate::backend::dispatch` resolves to `client/src/one.rs` dispatch. In bin `two`, both `shared` and `shared_again` module instances resolve to `client/src/two.rs` dispatch. Same source range, distinct module/target contexts. Never merge the definitions by path/range alone or assert both destinations for all instances. |
| client/src/bin/one.rs and two.rs | Distinct `main` definitions; macro arguments in assertions reach the corresponding `run` module instance(s). |
| client/src/lib.rs `selected` | Default loads `ordinary.rs` and `chosen` calls engine `work`; extra loads `optional.rs` and `chosen` calls engine `other`. No active edge from the other file in that profile. |
| client/src/lib.rs `linux_only::nested` | Active only for Linux plus extra. Resolves engine `other`. Inactive on Windows/Android and Linux default. |
| client/src/lib.rs `tests::inline_test` | In test-enabled lib only, assert argument reaches `two::dispatch`; not a production call. |
| client/src/calls.rs `aliased` | Renamed dependency and re-export resolve engine `operations::work`, not `other`; preserve source evidence. |
| `reference_only` | Reference to engine `work`, not invocation. |
| `macro_nested` | Macro dependencies on outer/inner; calls to `work` from input `alias()` and `other` from expansion. Distinguish input-origin from generated-origin where supported. No fake literal original span for generated tokens. |
| `macro_proc` | Macro identity `macros/src/lib.rs` generated_call, generated call to engine `work`; invocation/expansion evidence, not a claim that macro definition itself executes engine work at runtime. |
| `operator` | `Number` constructor occurrences and overloaded Add implementation in `engine/src/operations.rs`; no claim of a primitive addition as the outer operator. If only trait contract known, record separately. |
| `defaulted` | Defaulted's `value` uses trait default body in `engine/src/traits.rs`; must not point to Overridden. Body calls `work`. |
| `overridden` | Concrete Overridden implementation `value` in traits.rs, body calls `other`. |
| `generic` | DefaultOp::value contract; no unconditional implementation destination. |
| `closure` | Closure body calls engine `work`; invocation of the local closure is a closure invocation, not a direct call to `work`. Retain closure ownership/context if exposed. |
| `indirect` | Function-pointer invocation, no proven concrete callee. |
| client/build.rs and generated.rs | Build script writes file, `include!` loads generated source containing `generated` calling engine `other`. Distinct build target/host context and generated source; retain include origin and exact generated path/span or explicit unavailable. No runtime call edge from build.rs to engine `other` based on string text. |
| client/tests/acceptance.rs | Integration test target membership; calls inside assertions resolve to actual functions. Feature-specific branch respects cfg; test relationships not production. |
| Negative workspace `unresolved` | Missing module/function cannot be mapped to local `valid` based on name. Preserve unresolved status if observable. |
| Negative workspace `broken` | Parse/analysis diagnostic; valid function may still be found, but never silently report complete valid analysis. |
| Linux repeat | Equivalent normalized facts with all distinct target/module contexts retained. |

For macro provenance, record whether the analyzer exposes a structured expansion call site, original call-site mapping, token origin or only an enclosing invocation. Report limitations independently from resolution correctness. The fixture does not exhaust Rust semantics; no complete runtime/data-flow guarantee follows.
