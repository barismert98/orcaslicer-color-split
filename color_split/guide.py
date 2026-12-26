# SPDX-License-Identifier: GPL-3.0-or-later
"""The assembly guide: one HTML file beside the parts that opens in any browser, also on a phone,
with the split model in 3D, what prints in which color, and which piece goes where."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from .view import Scene


def viewer_script() -> str:
    return resources.files("color_split.ui").joinpath("viewer.js").read_text(encoding="utf-8")


def write(path: Path, name: str, scene: Scene, pieces: list[dict], plates: list[dict]) -> None:
    """``pieces`` and ``plates`` are the rows of messages.py."""
    data = {"name": name, "about": scene.about, "chunks": scene.chunks(), "pieces": pieces,
            "plates": plates}
    page = resources.files("color_split.ui").joinpath("guide.html").read_text(encoding="utf-8")
    page = page.replace("__VIEWER__", viewer_script()).replace("__DATA__", _for_script(data))
    path.write_text(page, encoding="utf-8")


def _for_script(data: dict) -> str:
    """JSON that cannot end the <script> it stands in, whatever the object is called."""
    return json.dumps(data).replace("<", "\\u003c")
