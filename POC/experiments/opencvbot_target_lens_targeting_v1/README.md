# OpenCVBot Target Lens resolution-independent targeting (`opencvbot-target-lens-targeting-v1`)

Fixes targeting on scaled, stretched and high-DPI RuneLite clients:

- Maps Target Lens logical canvas coords through the live AWT canvas child rectangle (`feed_canvas_mapping`).
- Captures the full window then crops the client area so frame coordinates match client/mouse coordinates.
- Matches hover-tooltip words across both-axis UI scales (0.70-2.15x), with horizontal advance variants.

Live validation on PID 20888 (logical canvas 765x518, physical canvas 1051x713) produced a verified attack in cursor and background modes, followed by observed goblin deaths. Full OpenCVBot suite: 162 passed.
