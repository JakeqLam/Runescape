# TI-004 Continuous Curriculum Evaluation

- Experiment: `ti-004-continuous-curriculum-evaluation-v1` v1.0.0
- Baseline commit: `125398b`

## Real-frame dialogue modality and false-topic safety

- Non-modal chatbox specificity: **1.0** on 3 bundled real frames (no positive modal frame available)
- Spurious `guide_welcome` topic on normal chatbox OCR before TI-004: **True**
- Spurious `guide_welcome` topic after TI-004: **False** (eliminated: **True**)
- Modal classification: `False`; semantic payload after: `{'dialogue_status': 'known', 'active': False, 'topics': [], 'semantic_payload_present': True}`

## Shared dialogue panel detector

- DialogueObserver / shared / ChatOcr rect agreement: **1.0** (3/3 frames)

## Authorized execution simulation

- Observations/actions: **11** across 4 episodes
- Expected action accuracy: **1.0** | safe actions: **11** | unsafe actions: **0**
- Full-success episodes completed: **1** | negative episodes preserved: **3/3**
- Live control allowed: **False**

## Real observation status

- New real Gielinor Guide frames captured: **0**
- Real guide-stage perception measured: **False**
- Blocker: SuperHehe remains logged out (earlier observed at the Play Now login screen; the window is currently off-screen and session detection reports disconnected). Real Gielinor Guide welcome/experience/settings frames require manually operated login and gameplay. No synthetic frame was substituted for real observation evidence.

## Limitations

- No real annotated positive NPC dialogue-modal frame is available, so modal specificity is measured on non-modal real frames only; positive recall is unmeasured.
- Authorized execution simulation uses scripted semantic episodes with abstract action intents; it does not send live clicks or prove live-game execution.
- Fixed-classic Tutorial Island dialogue serif OCR remains OOD and abstains; real guide-stage perception remains blocked.
- Normal chatbox OCR text is retained as non-active chat observations and never drives NPC dialogue topics.
