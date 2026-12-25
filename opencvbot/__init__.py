"""OpenCV bot for Old School RuneScape (goblin farming in Lumbridge).

The package is built in layers:

* :mod:`opencvbot.vision`  - OpenCV template matching + colour-based loot hints
* :mod:`opencvbot.layout`  - maps HUD/UI regions of the client area to pixel masks
* :mod:`opencvbot.win32`   - finding, capturing and focusing the game window
"""

__version__ = "0.1.0"
