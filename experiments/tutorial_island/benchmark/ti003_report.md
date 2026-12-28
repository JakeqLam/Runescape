# TI-003 Shared Session Infrastructure and Continued Evaluation

- Experiment: `ti-003-shared-session-infrastructure-v1` v1.0.0
- Baseline commit: `e38c89d`

## Shared session infrastructure

- Shared session-state real-frame logged-in accuracy: **1.0** (2 real SuperHehe frames)
- Shared `opencvbot.session` vs `WorldObserver` agreement: **1.0**
- Authorized simulated login/session transitions passed: **5/5**
- Feed override checks passed: **True**
- Shared client selection checks passed: **4/4**

## Login capture privacy / redaction

- Login identity redaction verified: **True** (triggered=True, region changed=True, outside unchanged=True, state preserved=True)
- Bundled login frame marked redacted: **True**

## Continued perception evaluation

- Dialogue panel bbox IoU: **1.0** (TI-002 prior: 0.992366); exact manual bbox match: **True**
- Recorded panel rect: `[2, 331, 508, 461]` vs manual `[2, 331, 508, 461]`
- Login panel absence verified: **True**
- Fixed-classic Tutorial Island dialog OCR OOD abstained: **True**
- Real guide-stage perception measured: **False**

## Remaining blockers / limitations

- Capture status: **required_missing_real_guide_frames**
- SuperHehe remains at the Play Now login screen; manually operated real Gielinor Guide welcome/experience/settings dialogue frames are still unavailable.
- Session transitions are authorized offline simulations using fake capture/mouse/feed objects; no live clicks were performed.
- Real session-state accuracy covers the two bundled SuperHehe frames; additional real login fixtures are exercised in source unit tests.
- Fixed-classic Tutorial Island dialogue serif font OCR remains out of scope and abstains; real guide-stage perception remains unmeasured.
- Authentication remains user-initiated and manual for Jagex account credentials; the app never enters or stores credentials.
