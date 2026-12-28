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


BOAT = {"name": "boat",
        "parts": [{"file": "boat_base.stl"}, {"file": "boat_color2.stl"}, {"file": "boat_dowels.stl"}],
        "pieces": [{"name": "boat base"}, {"name": "boat #1 (filament 2)"}, {"name": "boat dowel for #1 (8 mm)"}]}
BOAT_ON_PLATES = [piece["name"] for piece in BOAT["pieces"]]


def test_the_split_object_and_its_parts_are_told_from_other_objects():
    for ours in ("boat", *BOAT_ON_PLATES, "boat_base", "boat_color2", "boat_color2_3", "boat_dowels_1"):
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


def test_the_page_scripts_parse(tmp_path):
    scripts = re.findall(r"<script>(.*?)</script>", PAGE.read_text("utf-8"), re.DOTALL)
    own = [script for script in scripts if "function " in script]  # the other one is a placeholder
    assert own
    for number, script in enumerate(own):
        path = tmp_path / f"page{number}.js"
        path.write_text(script, "utf-8")
        subprocess.run([NODE, "--check", str(path)], capture_output=True, text=True, check=True)


def call(names: tuple[str, ...], expression: str):
    """The value of a JavaScript ``expression`` that uses the page's own functions ``names``."""
    functions = "\n".join(page_function(name) for name in names)
    return json.loads(run_node(f"{functions}\nprocess.stdout.write(JSON.stringify({expression}));"))


@pytest.mark.parametrize("on_the_plate, landed", [
    (["boat"], "nothing"),                      # the user answered Cancel
    (["boat", "anchor"], "nothing"),
    (["boat", *BOAT_ON_PLATES], "beside"),      # imported: the original would print too
    (BOAT_ON_PLATES, "alone"),                  # opened as a project
])
def test_the_page_reads_off_the_plate_what_became_of_the_parts(on_the_plate, landed):
    expression = f"whatLanded({json.dumps(BOAT)}, {json.dumps(on_the_plate)})"
    assert call(("fromResult", "whatLanded"), expression) == landed


def test_the_original_is_named_as_the_thing_to_delete():
    """Imported as geometry, the parts stand beside the original; sliced so, it would print too."""
    html = PAGE.read_text("utf-8")
    assert "Delete ${S.result.name} before you slice, or it prints too." in html


@pytest.mark.parametrize("landed, swaps, wanted", [
    (None, False, False),                                # one filament on each plate: no tower needed
    ({"sent": True, "way": "project"}, False, False),
    ({"sent": True, "way": "plate"}, False, True),       # every color together on one plate
    ({"sent": False, "way": "plate"}, False, False),
    (None, True, True),                                  # paint left on a part: that plate swaps
])
def test_a_purge_tower_is_suggested_only_where_the_filament_changes(landed, swaps, wanted):
    result = json.dumps({"plates": [{"swaps": False}, {"swaps": swaps}]})
    assert call(("changesFilament",), f"changesFilament({result}, {json.dumps(landed)})") is wanted


PENDING = "Checking which plates need filament changes..."


def plate_list(*swaps: bool, filaments=None) -> list[dict]:
    filaments = filaments or range(1, len(swaps) + 1)
    return [{"filament": filament, "swaps": swap} for filament, swap in zip(filaments, swaps, strict=True)]


@pytest.mark.parametrize("plates, said", [
    (plate_list(False, False, False), "3 plates. Each prints with one spool."),
    (plate_list(False), "1 plate. It prints with one spool."),
    (plate_list(False, True, False),
     "1 of 3 plates needs filament changes. Check plate 2 before printing."),
    (plate_list(True, False, True),
     "2 of 3 plates need filament changes. Check plates 1 and 3 before printing."),
    # Two plates of filament 2, paint left on one: the plate is named, not the filament.
    (plate_list(False, False, True, filaments=[1, 2, 2]),
     "1 of 3 plates needs filament changes. Check plate 3 before printing."),
    (plate_list(True, True, True),
     "3 of 3 plates need filament changes. Check plates 1, 2 and 3 before printing."),
])
def test_the_page_says_which_plates_change_filament(plates, said):
    assert call(("platesText",), f"platesText({json.dumps(plates)}, {{}})") == said


@pytest.mark.parametrize("plates, ready", [
    (plate_list(False, True), None),  # the split is shown, its files are still being written
    ([], {}),
])
def test_plates_are_not_judged_before_they_are_known(plates, ready):
    assert call(("platesText",), f"platesText({json.dumps(plates)}, {json.dumps(ready)})") == PENDING


def test_the_page_never_promises_one_filament_on_each_plate():
    assert "one filament on each" not in PAGE.read_text("utf-8")


def landing_note(way: str, *swaps: bool, error: str = "") -> str:
    """What the page says once the parts are alone on the plates."""
    state = {"landing": False, "landed": {"sent": True, "way": way}, "error": error, "ready": {},
             "result": {**BOAT, "plates": plate_list(*swaps)}, "all": BOAT_ON_PLATES}
    stubs = f"const S = {json.dumps(state)}; const noteOf = lines => lines.join(' ');\n"
    functions = "\n".join(page_function(name) for name in
                          ("fromResult", "whatLanded", "platesText", "landingNote"))
    return run_node(f"{stubs}{functions}\nprocess.stdout.write(landingNote());")


def test_the_warning_about_filament_changes_stays_after_landing():
    assert "Check plate 2 before printing." in landing_note("project", False, True)
    assert "spool" not in landing_note("project", False, False)
    assert "Check plate" not in landing_note("plate", False, True)  # all parts share one plate there
    assert "Check plate" not in landing_note("project", False, True, error="Split failed")


@pytest.mark.parametrize("way, swaps, error, told", [
    ("project", (False, False), "", True),
    ("project", (False, True), "", False),
    ("project", (False, True), "Split failed", False),
    ("plate", (False, True), "", False),
])
def test_one_filament_per_plate_is_told_only_when_no_plate_changes_filament(way, swaps, error, told):
    note = landing_note(way, *swaps, error=error)
    assert note.startswith("The parts are on their own now.")
    assert ("Slice each plate and print it with its filament." in note) is told


@pytest.mark.parametrize("swaps", [(False, False), (False, True)])
def test_parts_added_to_one_plate_are_not_spoken_of_as_several(swaps):
    """Every color shares the plate there, so it changes filament even with no paint left."""
    assert landing_note("plate", *swaps) == (
        "The parts are on their own now. Slice this plate and check the filament changes before printing.")


def fit_test_after(*messages: dict) -> dict:
    """The fit test's button and note after a press and then ``messages`` from the plugin."""
    html = PAGE.read_text("utf-8")
    handlers = "\n".join(re.search(rf"^  {kind}\(m\) .*$", html, re.MULTILINE).group(0)
                         for kind in ("fit_test_saved", "fit_test_error"))
    functions = "\n".join(page_function(name) for name in ("writeFitTest", "fitSavedText", "drawFitTest"))
    return json.loads(run_node(f"""
        const S = {{}}, sent = [], nodes = {{"fit-test": {{}}, "fit-note": {{}}}};
        const $ = id => nodes[id], post = m => sent.push(m), render = () => drawFitTest();
        {functions}
        const HANDLERS = {{ {handlers} }};
        writeFitTest();
        for (const m of {json.dumps(messages)}) {{ HANDLERS[m.type](m); render(); }}
        process.stdout.write(JSON.stringify({{sent, button: nodes["fit-test"], note: nodes["fit-note"]}}));"""))


def test_the_fit_test_button_waits_for_the_file():
    pressed = fit_test_after()
    assert pressed["sent"] == [{"type": "fit_test"}]
    assert pressed["button"]["disabled"] is True and pressed["note"]["hidden"] is False


def test_the_page_says_where_the_fit_test_is():
    saved = fit_test_after({"type": "fit_test_saved", "file": "fit_2.3mf", "folder": "C:/out"})
    assert saved["button"]["disabled"] is False
    assert "fit_2.3mf" in saved["note"]["textContent"] and "C:/out" in saved["note"]["textContent"]
    assert "fault" not in saved["note"]["className"]


def test_a_fit_test_that_failed_can_be_tried_again():
    failed = fit_test_after({"type": "fit_test_error", "message": "disk full"})
    assert failed["button"]["disabled"] is False
    assert failed["note"]["textContent"] == "disk full" and "fault" in failed["note"]["className"]


def test_the_page_explains_the_fit_test():
    html = PAGE.read_text("utf-8")
    assert ("Use the filament and settings you plan to print with. Try each socket (S = Snug 0.10 mm, "
            "N = Normal 0.15 mm, L = Loose 0.25 mm) and choose the fit you like. If you change the fit, "
            "click Split again.") in html
    assert ">Print a fit test</button>" in html


@pytest.mark.parametrize("share, said", [(43.32, "43%"), (0.97, "under 1%"), (0.0, "under 1%"), (1.0, "1%")])
def test_shares_are_whole_percents(share, said):
    assert call(("shareText",), f"shareText({share})") == said


def glue_text(dowels_by_part: dict[int, list[float]]) -> str:
    pieces = [{"kind": "base", "number": 0, "dowels": []},
              *({"kind": "color", "number": n, "dowels": d} for n, d in dowels_by_part.items())]
    named = re.search(r"^const LOOSE_NAMED = \d+;", PAGE.read_text("utf-8"), re.MULTILINE).group(0)
    script = f"{named}\n{page_function('glueText')}\n"
    return json.loads(run_node(script + f"process.stdout.write(JSON.stringify(glueText({json.dumps({'pieces': pieces})})));"))


def test_the_parts_without_a_dowel_are_named_for_the_glue():
    held, loose = [8.0], []
    assert glue_text({1: held, 2: held}) == ""
    assert glue_text({1: held, 2: loose}) == "#2 has no dowel. A drop of glue holds it."
    assert glue_text({1: loose, 2: held, 3: loose}) == "#1 and #3 have no dowel. A drop of glue holds them."
    assert glue_text({1: loose, 2: loose}) == "No part has a dowel, so each one needs a drop of glue."


def test_many_loose_parts_are_counted_rather_than_listed():
    many = {1: [8.0], **{n: [] for n in range(2, 12)}}
    assert glue_text(many) == "10 parts have no dowel. A drop of glue holds them."


def test_the_buttons_set_their_own_text_color():
    """OrcaSlicer styles a plain button with white text, unreadable on the page's gray buttons."""
    html = PAGE.read_text("utf-8")
    for rule in (r"\.btn\{[^}]*", r"\.chip\{[^}]*"):
        assert "color:var(--orca-fg" in re.search(rule, html).group(0)


def test_the_page_offers_and_sends_the_dowel_fit_and_lay_flat():
    html = PAGE.read_text("utf-8")
    for needle in ('id="dowels"', 'id="flat"', 'dowel_fit: $("dowels").value',
                   'lay_flat: $("flat").checked'):
        assert needle in html
    for fit in ("off", "snug", "normal", "loose"):
        assert f'<option value="{fit}"' in html


@pytest.mark.parametrize(("on_the_plate", "said"), [
    ([BOAT["name"]], "not on the plate yet"),
    ([BOAT["name"], BOAT["parts"][0]["file"].removesuffix(".stl")], "from an earlier split"),
])
def test_a_new_split_says_what_the_plate_holds(on_the_plate, said):
    expression = f"beforeLanding({json.dumps(BOAT)}, {json.dumps(on_the_plate)})"
    assert said in call(("fromResult", "whatLanded", "beforeLanding"), expression)


WHITE, RED = {"filament": 1, "color": "#ffffff"}, {"filament": 2, "color": "#ff0000"}


@pytest.mark.parametrize(("state", "filaments"), [
    ({"result": {"base": WHITE, "found": [RED]}, "ledger": None, "known": []}, [1, 2]),
    ({"result": None, "ledger": {"base": WHITE, "colors": [RED]}, "known": []}, [1, 2]),
    ({"result": None, "ledger": None, "known": [WHITE, RED]}, [1, 2]),
    ({"result": None, "ledger": None, "known": []}, []),
])
def test_splitting_again_keeps_the_colors_already_known(state, filaments):
    expression = f"knownColors({json.dumps(state)}).map(row => row.filament)"
    assert call(("knownColors",), expression) == filaments


@pytest.mark.parametrize(("seq", "taken"), [(7, True), (6, True), (5, False)])
def test_a_color_reading_overtaken_by_split_is_still_taken(seq, taken):
    assert call(("isCurrentReading",), f"isCurrentReading({{seq: 7, overtaken: 6}}, {seq})") is taken
