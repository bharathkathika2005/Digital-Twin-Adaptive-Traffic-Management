# SUMO Truck Speed Restriction Provenance Investigation

**Scope:** Read-only inspection of the Scenario-II SUMO configuration, the two restriction XML copies, network/manifest metadata, F13/F17–F18 records, and local Git/install evidence. No simulator, tests, project scripts, or pipeline were run. No existing project files were changed.

## Findings

### Git provenance and current change

- `DT_GM_workday_dynamic_flow.sumocfg` is tracked and currently modified. `git diff` shows exactly two related changes: the additional file `in/add/motorway_restrictions.add.xml` was appended once to the existing `<additional-files>` list, and the old inline `<type id="highway.motorway"><restriction vClass="truck" speed="27.78"/></type>` block was removed.
- The tracked `HEAD` version contains the inline restriction and does not list the external restriction file. Git history for the SUMO config shows commit `cf5af97` (`Add files via upload`, 2022-06-10); neither external XML copy is tracked, so Git cannot establish when or why either was introduced.
- Current filesystem timestamps place the root XML copy at 2026-08-26 16:37:57, the modified SUMO config at 16:37:54, and the `in/add` XML at 16:39:15. These timestamps are consistent with a local edit sequence but do not establish authorship or intent.
- Current `git status --short` shows the SUMO config modified and both XML copies untracked. `network_config.json` and the F17/F18 draft are also untracked, so their presence is project evidence, not committed provenance.

### XML content and hashes

Both XML files parse to the same restriction declaration: type ID `highway.motorway`; restriction class `truck`; speed `27.78` (m/s as represented by the XML value). The root copy has an extra blank line after its XML declaration; their XML declarations/whitespace therefore differ and their byte hashes are not interchangeable.

| File | SHA-256 | Size |
|---|---|---:|
| `DT_GM_workday_dynamic_flow.sumocfg` | `38f161d8cf0b819f770bc624e66389ab94b668880b141350f57c97a50b5e9206` | 2,461 bytes |
| `in/add/motorway_restrictions.add.xml` (referenced file) | `ce9d97298a14994973c82f9cdfdc0f07e59b67f92578ce5a9dc7b4f6924b166c` | 169 bytes |
| `motorway_restrictions.add.xml` (root copy) | `83adc4a9146238ef81e5150b785d51ba1a9528d943262e44c027d2d876d8be39` | 169 bytes |

The current SUMO config contains one `<additional-files>` element and one occurrence of `in/add/motorway_restrictions.add.xml`; it has no inline `highway.motorway` definition. Thus the external restriction is listed once in this config. `network_config.json:41-54` also inventories the `in/add` file once in `additional_files`.

### Why it is listed in network metadata and F17/F18

- `F13_demand_route_readiness_investigation.md:77` describes the external XML as applying the truck speed restriction and explicitly says it expresses no route rewrite. F13 also lists it among the SUMO config's additional files at lines 27–30.
- `network_config.json:41-54` lists the external path as an additional network input. `F17_F18_eight_controller_manifest_draft.json:137-150` carries that same input inventory into the draft manifest.
- These records establish that the external XML was treated as a Scenario-II input by the network/draft metadata. They do **not** explain why the original inline declaration was moved out of the config. F17/F18 contains no approval or provenance for that edit.
- E6D/E6E diagnostic hash manifests also record the `in/add` XML hash. This establishes that some preserved diagnostics pinned the file as an input; it does not establish that the edit was intentional, semantically equivalent at runtime, or research-approved.

### Configuration and SUMO loading semantics

The SUMO config XML itself has only one external-file reference to this restriction, so there is no duplicate reference in the current config. F13 and the F17/F18 draft likewise represent it once in their input lists. The restriction has the same XML declaration payload as the removed inline block, but it is now loaded through the config's `additional-files` option rather than being declared directly in the `.sumocfg`.

The installed SUMO location was discoverable, but its `docs` directory was absent; no local installed configuration reference was available to establish the precise parser/merge semantics for a `<type>` restriction loaded from an additional file versus declared inline. No SUMO command was run. Static evidence therefore supports **same restriction content and intended scope**, but not runtime equivalence or load-order behavior.

Repository search found no source or documentation explaining the externalization. The current config is the only tracked location with the old inline block in Git `HEAD`; no other source dependency on that inline definition was found. Current input inventories and preserved diagnostic manifests instead refer to the external `in/add` path. The root-level XML copy is not referenced by the current SUMO config or `network_config.json`.

## Baseline recommendation

**Leave the decision unresolved because the evidence is insufficient.** Do not restore the inline block or treat the externalization as an approved baseline solely from the current files. The Git baseline is unambiguous (inline restriction), while the worktree and several later input inventories use the external file; the rationale and runtime equivalence are not documented. The safest next step is to obtain the change's provenance/owner confirmation and consult authoritative SUMO 1.27.1 documentation or a separately authorized controlled equivalence check before adopting either form as the evaluation baseline.

Static findings do not establish route validity, runtime behavior, or production demand approval.
