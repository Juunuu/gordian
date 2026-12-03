# Gordian Observatory

A desktop Obsidian view over Core-generated, local architectural observations, drawn as an interactive star map. Three.js/WebGL is the only renderer. The plugin never runs Cargo, invokes a shell, contacts a service, or decodes canonical snapshots. Existing Markdown vaults and CLI use are unaffected.

## Build and install

With Node.js 22+ (build/test only):

```sh
cd obsidian
npm ci
npm run build      # dist/main.js, dist/manifest.json, dist/styles.css
npm test           # model, metric oracles and layout physics (needs the Core analysis venv)
```

Copy the three `dist/` files into `<vault>/.obsidian/plugins/gordian/`, enable **Gordian Observatory**, and open it from the ribbon or the command palette. The layout worker is embedded; no Node/Python/Rust runtime is needed at run time. Tests use `PYTHON` when set, then `../.venv/bin/python`, then `python3`. WebGL2 and Web Crypto are required; `minAppVersion` is a proposed floor, not native-tested.

## Export

From WSL, write a Windows-local vault (replace paths and identifiers):

```sh
./gordian export "$S" --analysis "$A" --audit "$U" --output /mnt/c/dev/maps/bawi-observatory --observatory
./gordian compare "$B" "$C" --before-analysis "$A" --before-audit "$U" --island "$I" --rediscover \
    --vault /mnt/c/dev/maps/bawi-history --observatory --detail complete --output /tmp/fixed.json
```

Exports include captured source bytes; review before sharing.

## Using the Observatory

- **Map.** Each glowing cluster is a community. Its colour identifies it, its core area grows with its member file count and its nebula covers the space its files occupy; faint dust marks the member files. Lines are dependencies. They widen toward the file depended on, and arrowheads appear on emphasised lines, so direction never relies on colour. Files with no observed dependency sit on the outer belt. Optional file sizing uses lines of code (area ∝ lines, clamped). No sizes encode importance or quality.
- **Scales.** During camera movement, communities open into sub-communities and files as their projected cores or territories become large enough. Zoom out to aggregate again; hysteresis prevents flickering, and collapsed cores have bounded screen sizes. Manual choices take precedence. Connections between closed communities are aggregated, and every aggregate lists its exact directed file pairs and their evidence. Turn this off under *Visibility* if you prefer explicit control (double-click, or **Expand** in a dashboard).
- **Annotations.** Map names are compact and placed around nodes using measured text bounds, visible graph obstacles and screen space. Nested region captions yield to their visible children; low-priority labels disappear when the map is crowded. Full names remain in the sidebar and dashboards.
- **Interaction.** Click to select and open a dashboard. Alt-click or **Focus** moves the camera there. Drag a file or cluster to move it; the layout responds and then goes back to sleep. Escape closes the dashboard and returns the camera to where you were. Back/forward (Alt+←/→) restores the map, selection and camera. 2D is a flat orthographic map; 3D orbits the same coordinates.
- **Sidebar.** Overview, communities, files, seams, islands, history and pinned scope. A section appears only when the loaded export supports it. Search with Ctrl/Cmd+F.
- **Dashboards.** Files, communities, seams, audit islands, dependencies, evidence, entities, captured source and historical comparisons. Every figure is an exported Core fact or a transparent count over exported pairs (`src/metrics.ts`). Unavailable values show as “—”, never zero.
- **History.** *Baseline*, *Changes* and *Current*. In *Changes*, unchanged files recede; dashed lines are dependencies no longer observed, which is not confirmed removal. Coverage qualifications are shown first.
- **Agent reference.** Copies a short, exact reference: digests, dependency view, scope and the one reproducible `gordian` command. The Gordian skill owns the procedure.
- **Appearance.** Midnight and Porcelain themes, glow, star field, reduced motion, lower GPU quality and legend. *Troubleshooting* shows renderer diagnostics.

## Architecture

| Module | Responsibility |
|---|---|
| `artifacts.ts` | Content-checked export reader and validation (unchanged contract) |
| `atlas.ts` | Pure display cut: representatives, aggregated edges, expanded groups; exact pair conservation; colours |
| `physics.ts` | The single layout model: hierarchical seed, then link, Barnes–Hut repulsion, community cohesion, sweep-and-prune community separation, collision and a thin-disc force. Deterministic settle in the worker; the same forces on the main thread for dragging, sleeping when settled |
| `scene.ts`, `shaders.ts`, `navigation.ts` | One WebGL renderer with instanced billboards, nebulae, tapered bezier ribbons and arrowheads, a static sky, DOM annotations with obstacle-aware placement (`labels.ts`), screen-space picking and dragging. Renders on demand; perspective (3D) and orthographic (2D) cameras share one coordinate space |
| `observatory.ts` | The view: one interaction state, history, semantic zoom, lifecycle |
| `sidebar.ts`, `dashboard.ts`, `charts.ts`, `ui.ts` | Navigation, object dashboards and lightweight SVG charts |
| `metrics.ts`, `handoff.ts` | Deterministic summaries; investigation references |

Positions are presentation only and never semantic evidence. Representative positions are recomputed from live file coordinates, so changing the cut never reorganises the graph. The render loop and the simulation stop whenever nothing moves.

## Export contract

P6 uses Observatory package schema 3. Context labels, native relationship kinds, source languages, derived locations and diagnostics are supplied by the producer-neutral snapshot. Rebuild the plugin and regenerate the vault; older Observatory packages are not supported.

`gordian/manifest.json` binds `catalog.json` by raw byte SHA-256 and size. The catalog binds one or two observation descriptors, up to two comparison descriptors, and every member's bytes. Observation overviews carry workspace files, directed pairs, partition levels and metrics, contexts, roles, audit scope references and coverage. Bounded record blocks and lookup pages hold canonical relationships, entities, modules, files, communities and scopes. Captured source is stored separately. Comparison overviews carry inventory, correspondence, directed pair references, statuses, qualifications and measurements. Schema 2 is required. The plugin checks descriptors and pair conservation. Core owns discovery, comparison and measurement.

## Native acceptance (not yet run)

Install into a Windows-local vault and check:

1. Readability at common DPI.
2. Picking in dense regions.
3. Dragging, semantic zoom, 2D/3D, theme switching, context loss, and close/reopen.
4. GPU frame time and idle frames on real hardware.
5. Counts against the CLI for a genuine Bawi export and history.

Headless-browser validation of the same view code is recorded in `../VALIDATION.md`; it is not native acceptance.
