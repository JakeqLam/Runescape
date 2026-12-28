# TI-001 Tutorial Island — RuneScape Guide Benchmark

- Experiment: `ti-001-runescape-guide-benchmark-v1` v1.0.0
- Curriculum objective: `tutorial_island_gielinor_guide_v1` v1.0.0 (4 steps)
- Dataset manifest: `ti001_tutorial_island_v1` v1.0.0

## Reasoning/comparative benchmark (authorized simulation; not perception evidence)

- Observations: **11** across 4 episodes/modes
- Independent decision accuracy: **1.0**
- Reference-assisted decision accuracy: **1.0**
- Comparative decision accuracy: **1.0**
- Independent status / completion accuracy: **1.0 / 1.0**
- Reference hint availability when active step exists: **1.0**
- Comparative discrepancy accuracy: **1.0**
- Independent vs reference progression identical: **True**
- Reference never changes completion: **True**

## Real SuperHehe capture smoke (pixel-only observation -> QH-001)

- Frame: `superhehe_001` from `RuneLite - SuperHehe` (1036x493), SHA-256 `9ebe8d25a7f3bec5...`
- Stage annotation: `tutorial_after_gielinor_guide_moving_on`
- Dialogue panel expected/predicted: **True / True** (accuracy 1.0)
- Dialogue abstained: **True**; manual lines **2**, extracted **0**; text recall **0.0**; false transcriptions **0**
- Inventory panel expected/predicted open: **False / False** (accuracy 1.0)
- QH decision status: **blocked_unknown**; fail-closed without world evidence: **True**
- Manual semantic input used: **False**; pixel latency **333.647 ms**

## Capability gaps / blockers

- Capture plan status: **required_missing_real_guide_frames**; minimum frames: 6
- Repository has one real post-guide SuperHehe frame but no real annotated frames covering the Gielinor Guide welcome/experience/settings dialogue sequence.
- Real Gielinor Guide stage perception measured: **False**

## Limitations

- Reasoning simulation observations are authorized simulation payloads, not real perception measurements and not substituted for pixel-recognition accuracy.
- Upstream Quest Helper v4.19.0 has no Tutorial Island helper and no verified supported external API; optional reference provider is a locally recorded wiki-derived reference artifact.
- Real SuperHehe capture covers the post-guide Moving on frame only; Gielinor Guide welcome/experience/settings dialogue frames are still required for real guide-stage perception measurement.
- Existing shared OCR has no general dialogue transcription; the real frame dialogue observer abstains and the app/benchmark do not claim text extraction accuracy.
- No automated live-game control was implemented; captures and live viewport are read-only and human-operated.
