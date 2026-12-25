"""Entry point for the Tkinter control panel (used by the .exe build too).

Run with::

    uv run python -m opencvbot.tools.run_ui
"""

from __future__ import annotations

from opencvbot.gui import main

if __name__ == "__main__":
    main()
