# TI-002 Tutorial Island Evaluation

- Experiment: `ti-002-tutorial-island-evaluation-v1` v1.0.0
- Baseline: TI-001 commit `a2f55c2`

## Real frame world state and dialogue panel

- World-frame accuracy: **1.0** (2 real SuperHehe frames); false logged-in claims: **0**
- Dialogue panel presence accuracy: **1.0**; mean bbox IoU: **0.992366**

## Dialogue chatbox OCR

- Baseline (no OCR provider): character accuracy **0.0**, abstention rate **1.0**
- Held-out leave-one-line-out char accuracy: **0.932292**, line-exact accuracy **0.733333** (11/15 lines, 537/576 glyphs, 11 unknown)
- Cross-frame no_fail -> reach: **0.940653** char accuracy
- Cross-frame reach -> no_fail: **0.849372** char accuracy
- Fixed-classic Tutorial Island dialogue font OOD: abstained **True** (confidence 0.462922)

## Replayed real SuperHehe episode

- Before TI-001: world block `unknown`, decision **blocked_unknown**, completion **False**
- After TI-002: world block `known`, decision **ready**, active step **locate_gielinor_guide**, completion **False**
- Fail-closed completion preserved: **True**

## Remaining blockers / limitations

- Capture plan: **required_missing_real_guide_frames**
- SuperHehe is at the login screen and no manually operated real Gielinor Guide welcome/experience/settings dialogue frames are available; no synthetic perception evidence was substituted.
- Real world-state accuracy covers two bundled SuperHehe frames (one in-game logout panel and one login screen); additional real login fixtures are covered by unit tests, not this bundle.
- Chatbox OCR is measured on real resumable-level chatbox fixtures; the fixed-classic Tutorial Island dialogue serif font is out-of-distribution and the OCR abstains rather than claiming recognition.
- The OCR held-out metrics are character-level on real chatbox lines; word/option semantics and Gielinor Guide dialogue topics remain unmeasured until real guide frames exist.
- The SuperHehe Moving-on frame advances only to QH-001 ready/locate_gielinor_guide with world known; entity/dialogue evidence is still unknown so objective completion remains false.
