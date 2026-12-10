"""The page's rule for a fresh object list, run in Node. The rule is a pure function in page.html,
so it is cut out of the page and called directly; the rest of the page needs a browser."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[1] / "color_split" / "ui" / "page.html"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js is not installed")


def page_function(name: str) -> str:
    return re.search(rf"^function {name}\(.*?^}}", PAGE.read_text("utf-8"),
                     re.MULTILINE | re.DOTALL).group(0)


def run_node(script: str) -> str:
    return subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout


def objects_action(state: dict, empty: bool, changed: bool, only_result_objects: bool = False) -> str:
    args = ", ".join(json.dumps(a) for a in (state, empty, changed, only_result_objects))
    return run_node(f"{page_function('objectsAction')}\nprocess.stdout.write(objectsAction({args}));")


def from_result(result: dict, object_name: str) -> bool:
    call = f"fromResult({json.dumps(result)}, {json.dumps(object_name)})"
    return json.loads(run_node(f"{page_function('fromResult')}\nprocess.stdout.write(JSON.stringify({call}));"))


BOAT = {"name": "boat", "parts": [{"file": "boat_base.stl"}, {"file": "boat_color2.stl"},
                                  {"file": "boat_dowels.stl"}]}


def test_the_split_object_and_its_parts_are_told_from_other_objects():
    for ours in ("boat", "boat_base", "boat_color2", "boat_color2_3", "boat_dowels_1"):
        assert from_result(BOAT, ours), ours
    for other in ("boat2", "boat_basement", "anchor"):
        assert not from_result(BOAT, other), other


def test_a_plate_holding_only_the_split_object_and_its_parts_keeps_the_result():
    """Opened as a project, the parts replace the plate: the object list changes, but the
    result card and its print-setting suggestions are still about what is on the plate."""
    assert objects_action(FINISHED, empty=False, changed=True, only_result_objects=True) == "keep"
    assert objects_action({**FINISHED, "force": True}, False, True, True) == "rescan"  # â†» by hand
    assert objects_action(IDLE, empty=False, changed=True, only_result_objects=False) == "rescan"


IDLE = {"busy": False, "force": False, "result": None}
FINISHED = {**IDLE, "result": {"added": True}}


def test_an_empty_list_right_after_a_split_keeps_the_result():
    """OrcaSlicer's 3MF dialog can hold the scene empty while the parts are added to the plate."""
    assert objects_action(FINISHED, empty=True, changed=True) == "keep"


def test_an_empty_list_without_a_result_clears_the_tab():
    assert objects_action(IDLE, empty=True, changed=True) == "clear"


def test_another_object_is_read_again():
    assert objects_action(IDLE, empty=False, changed=True) == "rescan"
    assert objects_action(FINISHED, empty=False, changed=True) == "rescan"


def test_refresh_reads_again_and_a_split_in_progress_is_left_alone():
    assert objects_action({**FINISHED, "force": True}, empty=False, changed=False) == "rescan"
    assert objects_action({**IDLE, "busy": True}, empty=False, changed=True) == "keep"
    assert objects_action(FINISHED, empty=False, changed=False) == "keep"


def test_the_page_script_parses(tmp_path):
    script = re.search(r"<script>(.*)</script>", PAGE.read_text("utf-8"), re.DOTALL).group(1)
    path = tmp_path / "page.js"
    path.write_text(script, "utf-8")
    subprocess.run([NODE, "--check", str(path)], capture_output=True, text=True, check=True)


def plate_steps(laid_flat: bool) -> list[str]:
    """The steps the result card lists once the parts are on the plate, as plain text."""
    call = f"process.stdout.write(JSON.stringify(plateSteps({json.dumps(laid_flat)})));"
    steps = json.loads(run_node(f"{page_function('plateSteps')}\n{call}"))
    return ["".join(bit["b"] if isinstance(bit, dict) else bit for bit in step) for step in steps]


def test_the_first_step_is_to_keep_the_original_out_of_the_print():
    """Imported as geometry, the parts land on the original; sliced so, it would print too."""
    first = plate_steps(True)[0]
    assert "original" in first and "only the parts print" in first


def test_parts_already_laid_flat_are_not_sent_to_lay_on_face():
    assert not any("Lay on face" in step for step in plate_steps(True))
    assert any("Lay on face" in step for step in plate_steps(False))


def test_the_page_offers_and_sends_the_dowel_fit_and_lay_flat():
    html = PAGE.read_text("utf-8")
    for needle in ('id="dowels"', 'id="flat"', 'dowel_fit: $("dowels").value',
                   'lay_flat: $("flat").checked'):
        assert needle in html
    for fit in ("off", "snug", "normal", "loose"):
        assert f'<option value="{fit}"' in html
